#!/usr/bin/env python3
"""Use the installed CHIRP driver to manage a UV-5R Mini image."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
import textwrap
import time

os.environ.setdefault("CHIRP_TESTENV", "1")

import yaml

from chirp import chirp_common, directory, import_logic, serialtrace
from chirp.cli import main as chirp_cli
from chirp.settings import (
    RadioSetting,
    RadioSettingValueBoolean,
    RadioSettingValueList,
    RadioSettingValueString,
)


MODEL = "Baofeng_UV-5R_Mini"
DEFAULTS = {
    "duplex": "",
    "offset_mhz": "0.000000",
    "tone_mode": "",
    "tx_tone_hz": 88.5,
    "rx_tone_hz": 88.5,
    "dtcs_code": "023",
    "dtcs_polarity": "NN",
    "rx_dtcs_code": "023",
    "cross_mode": "Tone->Tone",
    "mode": "NFM",
    "skip": False,
    "power_w": 1.0,
}
CHANNEL_KEYS = set(DEFAULTS) | {"location", "name", "frequency_mhz", "comment", "extra"}

BASIC_SETTINGS = {
    "squelch": "squelch",
    "timeout_timer": "tot",
    "dual_watch": "dualstandby",
    "power_on_display": "powerondistype",
    "voice_language": "voice",
    "voice_prompts": "voicesw",
    "backlight": "backlight",
    "auto_lock": "autolock",
    "beep": "beep",
    "roger_beep": "roger",
    "channel_a_display": "chadistype",
    "channel_b_display": "chbdistype",
    "battery_save": "savemode",
    "timeout_warning": "totalarm",
    "pilot_tone": "tone",
    "side_tone": "sidetone",
    "tail_clear": "tailclear",
    "scan_mode": "scanmode",
    "alarm_mode": "alarmmode",
    "alarm_sound": "alarmtone",
    "keypad_lock": "keylock",
    "menu_timeout": "menuquittime",
    "send_id_delay": "pttdly",
    "tone_scan_save": "ctsdcsscantype",
    "side_key_1_short": "key1short",
    "channel_a_mode": "chaworkmode",
    "channel_b_mode": "chbworkmode",
    "repeater_tail_clear": "rpttailclear",
    "repeater_tail_delay": "rpttaildet",
    "reset_menu": "rstmenu",
    "voice_activation": "voxsw",
    "voice_activation_sensitivity": "vox",
    "voice_activation_delay": "voxdlytime",
    "bluetooth": "bluetooth",
    "disable_fm_radio": "fmenable",
}
VFO_SETTINGS = {
    "frequency_mhz": "freq",
    "shift": "sftd",
    "offset_mhz": "offset",
    "power": "lowpower",
    "bandwidth": "wide",
    "signal_code": "scode",
    "tuning_step": "step",
}
DTMF_SETTINGS = {
    "tone_on": "ani.dtmfon",
    "tone_off": "ani.dtmfoff",
    "decoder_hangup": "settings.hangup",
    "separator": "ani.separatecode",
    "group_call": "ani.groupcallcode",
    "up_code": "upcode.code",
    "down_code": "downcode.code",
}
ANI_SETTINGS = {"code": "ani.code", "send": "ani.aniid"}
EXTRA_SETTINGS = {
    "busy_channel_lockout": "bcl",
    "ptt_id": "pttid",
    "signal_code": "scode",
    "receive_dtmf": "sqmode",
    "frequency_hopping": "fhss",
}


class UniqueKeyLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str):
            raise ValueError(f"YAML mapping keys must be strings: {key!r}")
        if key in mapping:
            raise ValueError(f"Duplicate YAML key: {key}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def read_yaml(path):
    with Path(path).open(encoding="utf-8") as file:
        result = yaml.load(file, Loader=UniqueKeyLoader)
    if not isinstance(result, dict):
        raise ValueError(f"{path}: expected a YAML mapping")
    return result


def linked_file(root, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError("Linked YAML paths must be relative paths")
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Linked YAML path is outside the config directory: {name}")
    return path


def check_keys(mapping, allowed, context):
    if not isinstance(mapping, dict):
        raise ValueError(f"{context}: expected a mapping")
    unknown = set(mapping) - allowed
    if unknown:
        raise ValueError(f"{context}: unknown keys {sorted(unknown)}")


def parse_mhz(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,3}\.\d{1,6}", value):
        raise ValueError(f"{field} must be a quoted decimal MHz string")
    return chirp_common.parse_freq(value)


def make_memory(data):
    check_keys(data, CHANNEL_KEYS, "channel")
    number = data.get("location")
    if type(number) is not int or not 1 <= number <= 999:
        raise ValueError("Channel location must be an integer from 1 to 999")
    if not isinstance(data.get("name"), str):
        raise ValueError(f"Memory {number}: name must be text (empty is allowed)")
    if type(data["skip"]) is not bool:
        raise ValueError(f"Memory {number}: skip must be true or false")
    if type(data["power_w"]) not in (int, float) or data["power_w"] not in (1, 4):
        raise ValueError(f"Memory {number}: power_w must be 1.0 or 4.0")
    for field in ("dtcs_code", "rx_dtcs_code"):
        if not isinstance(data[field], str) or not re.fullmatch(r"\d{3}", data[field]):
            raise ValueError(f"Memory {number}: {field} must be a quoted three-digit code")
    for field in ("tx_tone_hz", "rx_tone_hz"):
        if type(data[field]) not in (int, float):
            raise ValueError(f"Memory {number}: {field} must be a numeric frequency")
    for field in ("duplex", "tone_mode", "dtcs_polarity", "cross_mode", "mode"):
        if not isinstance(data[field], str):
            raise ValueError(f"Memory {number}: {field} must be text; quote YAML 'off'")
    if not isinstance(data.get("comment", ""), str):
        raise ValueError(f"Memory {number}: comment must be text")

    memory = chirp_common.Memory()
    memory.number = number
    memory.name = data["name"]
    memory.freq = parse_mhz(data.get("frequency_mhz"), "frequency_mhz")
    memory.duplex = data["duplex"]
    memory.offset = parse_mhz(data["offset_mhz"], "offset_mhz")
    memory.tmode = data["tone_mode"]
    memory.rtone = float(data["tx_tone_hz"])
    memory.ctone = float(data["rx_tone_hz"])
    memory.dtcs = int(data["dtcs_code"])
    memory.rx_dtcs = int(data["rx_dtcs_code"])
    memory.dtcs_polarity = data["dtcs_polarity"]
    memory.cross_mode = data["cross_mode"]
    memory.mode = data["mode"]
    memory.skip = "S" if data["skip"] else ""
    memory.power = chirp_common.parse_power(str(data["power_w"]))
    memory.comment = data.get("comment", "")
    return memory


def friendly_settings(document):
    check_keys(document, {"basic", "work_mode", "dtmf"}, "settings file")
    result = {}

    def translate(values, names, context, prefix=""):
        check_keys(values, set(names), context)
        return {prefix + names[key]: value for key, value in values.items()}

    if "basic" in document:
        result["basic"] = translate(document["basic"], BASIC_SETTINGS, "basic", "settings.")
    if "work_mode" in document:
        work = document["work_mode"]
        check_keys(work, {"a", "b"}, "work_mode")
        result["workmode"] = {}
        for side, values in work.items():
            result["workmode"]["vfo" + side.upper()] = translate(
                values, VFO_SETTINGS, f"work_mode.{side}", f"vfo.{side}."
            )
    if "dtmf" in document:
        dtmf = document["dtmf"]
        check_keys(dtmf, set(DTMF_SETTINGS) | {"ani", "signal_codes"}, "dtmf")
        result["dtmfe"] = translate(
            {key: value for key, value in dtmf.items() if key in DTMF_SETTINGS},
            DTMF_SETTINGS, "dtmf"
        )
        if "ani" in dtmf:
            result["dtmfe"].update(translate(dtmf["ani"], ANI_SETTINGS, "dtmf.ani"))
        if "signal_codes" in dtmf:
            codes = dtmf["signal_codes"]
            if not isinstance(codes, list):
                raise ValueError("dtmf.signal_codes must be a list")
            seen = set()
            for entry in codes:
                check_keys(entry, {"slot", "code", "name"}, "dtmf.signal_codes entry")
                slot = entry.get("slot")
                if type(slot) is not int or not 1 <= slot <= 20 or slot in seen:
                    raise ValueError("Signal-code slots must be unique integers from 1 to 20")
                seen.add(slot)
                for field in ("code", "name"):
                    if field in entry:
                        result["dtmfe"][f"pttid/{slot - 1}.{field}"] = entry[field]
    return result


def merge_settings(target, incoming, path=()):
    for key, value in incoming.items():
        location = path + (key,)
        if isinstance(value, dict):
            existing = target.setdefault(key, {})
            if not isinstance(existing, dict):
                raise ValueError(f"Duplicate setting: {'/'.join(location)}")
            merge_settings(existing, value, location)
        elif key in target:
            raise ValueError(f"Duplicate setting: {'/'.join(location)}")
        else:
            target[key] = value


def load_config(path):
    path = Path(path).resolve()
    root = path.parent
    config = read_yaml(path)
    check_keys(config, {"version", "settings", "settings_files", "channel_files", "defaults"}, "config")
    version = config.get("version")
    if type(version) is not int or version not in (1, 2):
        raise ValueError("config: version must be 1 or 2")
    if (version == 1 and "settings_files" in config) or (
        version == 2 and "settings" in config
    ):
        raise ValueError("config: use settings for version 1 or settings_files for version 2")
    defaults = config.get("defaults", {})
    check_keys(defaults, set(DEFAULTS), "defaults")
    defaults = DEFAULTS | defaults
    files = config.get("channel_files")
    if not isinstance(files, list) or not files:
        raise ValueError("config: channel_files must be a nonempty list")
    memories = []
    seen = set()
    for name in files:
        document = read_yaml(linked_file(root, name))
        check_keys(document, {"channels"}, str(name))
        channels = document.get("channels")
        if not isinstance(channels, list):
            raise ValueError(f"{name}: channels must be a list")
        for channel in channels:
            check_keys(channel, CHANNEL_KEYS, str(name))
            memory = make_memory(defaults | channel)
            if memory.number in seen:
                raise ValueError(f"Duplicate channel location: {memory.number}")
            seen.add(memory.number)
            extra = channel.get("extra", {})
            if not isinstance(extra, dict):
                raise ValueError(f"Memory {memory.number}: extra must be a mapping")
            if version == 2:
                check_keys(extra, set(EXTRA_SETTINGS), f"Memory {memory.number}: extra")
                extra = {EXTRA_SETTINGS[key]: value for key, value in extra.items()}
            memories.append((memory, extra))
    if not memories:
        raise ValueError("No channels were specified")
    if version == 1:
        settings = read_yaml(linked_file(root, config.get("settings")))
    else:
        files = config.get("settings_files")
        if not isinstance(files, list) or not files:
            raise ValueError("config: settings_files must be a nonempty list")
        settings = {}
        for name in files:
            merge_settings(settings, friendly_settings(read_yaml(linked_file(root, name))))
    return memories, settings


def walk_settings(group, path=()):
    for item in group:
        if isinstance(item, RadioSetting):
            yield path + (item.get_name(),), item
        else:
            yield from walk_settings(item, path + (item.get_name(),))


def flatten_settings(mapping, supported, path=()):
    for key, value in mapping.items():
        current = path + (key,)
        if isinstance(value, dict):
            if not any(item[:len(current)] == current for item in supported):
                raise ValueError(f'Unknown settings group: {"/".join(current)}')
            yield from flatten_settings(value, supported, current)
        else:
            yield current, value


def write_friendly_settings(radio, output, groups, values=None):
    supported = dict(walk_settings(radio.get_settings()))
    if values is None:
        values = {path: setting.value.get_value() for path, setting in supported.items()}
    expected = {
        *(("basic", "settings." + name) for name in BASIC_SETTINGS.values()),
        *(("workmode", "vfo" + side.upper(), f"vfo.{side}.{name}")
          for side in ("a", "b") for name in VFO_SETTINGS.values()),
        *(("dtmfe", name) for name in DTMF_SETTINGS.values()),
        *(("dtmfe", name) for name in ANI_SETTINGS.values()),
        *(("dtmfe", f"pttid/{slot}.{field}")
          for slot in range(20) for field in ("code", "name")),
    }
    if set(supported) != expected or set(values) != expected:
        raise ValueError("Settings do not match the supported UV-5R Mini schema")
    if groups == {"dtmf"}:
        lines = [
            "# DTMF (dual-tone multi-frequency) signalling settings.",
            "# DTMF sends codes using audible pairs of tones, like a telephone keypad.",
            "#",
            "# - Edit values, not keys; keep codes quoted to preserve leading zeros.",
            "# - This file may contain radio IDs or signalling codes; review before sharing.",
            "# - PTT: push-to-talk button; PTT-ID: an identifier sent with a transmission.",
            "# - VFO: direct frequency-tuning mode.",
            "# - ANI: automatic number identification, a radio's signalling code.",
            "# - BOT/EOT: beginning/end of transmission.",
        ]
    else:
        lines = [
            "# Basic and direct-tuning settings for a UV-5R Mini.",
            "#",
            "# - Edit values, not keys; allowed values come from the CHIRP driver.",
            "# - Keep quoted strings quoted; booleans are true or false.",
            "# - Settings may contain radio IDs or signalling codes; review before sharing.",
            "# - See the UV-5R Mini README glossary for abbreviations and examples.",
            "#",
            "# Common terms:",
            "# - PTT: push-to-talk button; TX: transmit; RX: receive.",
            "# - VFO: direct frequency tuning; MR: memory recall (saved channels).",
            "# - DTMF: dual-tone multi-frequency, tones used for signalling.",
            "# - ANI: automatic number identification; PTT-ID: a transmitted ID.",
            "# - CTCSS: continuous tone-coded squelch system; DCS: digital-coded",
            "#   squelch. These are signalling methods, not privacy or encryption.",
            "# - VOX: voice-operated transmit; KB: keypad; FM: frequency modulation.",
            "# - Hz/kHz/MHz: hertz/kilohertz/megahertz; ms: milliseconds.",
        ]
        if "dtmf" in groups:
            lines[0] = "# Basic, direct-tuning and DTMF settings for a UV-5R Mini."
            lines.append("# - BOT/EOT: beginning/end of transmission.")

    def write_setting(key, path, indent):
        prefix = " " * indent
        item = supported[path]
        value = item.value
        lines.append("")
        label = item.get_shortname().replace("\n", " ")
        lines.append(f"{prefix}# {label}")
        description = item.__doc__
        if path[0] == "workmode" and path[-1].endswith(".scode"):
            description = (
                "Selects a DTMF signal-code slot from dtmf.signal_codes."
            )
        elif path[0] == "dtmfe" and path[-1].startswith("pttid/") and path[-1].endswith(".name"):
            description = (
                "Sets the signal-code name. The radio stores at most 10 GB2312-encoded "
                "bytes; non-ASCII characters can use more than one byte."
            )
        if description and description != item.get_name():
            for line in textwrap.wrap(description, width=max(40, 88 - indent)):
                lines.append(f"{prefix}# {line}")
        if isinstance(value, RadioSettingValueList):
            lines.append(f"{prefix}# Allowed values:")
            for option in value.get_options():
                lines.append(f"{prefix}# - {json.dumps(option, ensure_ascii=False)}")
        elif isinstance(value, RadioSettingValueBoolean):
            lines.append(f"{prefix}# Allowed values: true or false")
        elif isinstance(value, RadioSettingValueString):
            lines.append(f"{prefix}# CHIRP field length: {value.minlength}-{value.maxlength} characters")
            if path[0] == "dtmfe" and path[-1].startswith("pttid/") and path[-1].endswith(".code"):
                lines.append(f"{prefix}# The driver recommends at most 3 digits on this radio.")
        if path[0] == "workmode" and path[-1].endswith(".step"):
            lines.append(f"{prefix}# Units: kHz (kilohertz).")
        lines.append(f"{prefix}{key}: {json.dumps(values[path], ensure_ascii=False)}")

    if "basic" in groups:
        lines.extend(["", "# Basic radio settings.", "basic:"])
        for key, name in BASIC_SETTINGS.items():
            write_setting(key, ("basic", "settings." + name), 2)
    if "work_mode" in groups:
        lines.extend(["", "# Direct frequency tuning for displays A and B.", "work_mode:"])
        for side in ("a", "b"):
            lines.extend(["", f"  {side}:"])
            for key, name in VFO_SETTINGS.items():
                write_setting(key, ("workmode", "vfo" + side.upper(), f"vfo.{side}.{name}"), 4)
    if "dtmf" in groups:
        lines.extend([
            "", "# DTMF (dual-tone multi-frequency) signalling.", "dtmf:",
            "", "  # Signal-code slots are numbered 1 to 20.",
            "  # Select a slot in a channel or VFO; codes are not the radio's ANI.",
            "  signal_codes:",
        ])
        for slot in range(1, 21):
            lines.extend(["", f"    - slot: {slot}"])
            for field in ("code", "name"):
                write_setting(field, ("dtmfe", f"pttid/{slot - 1}.{field}"), 6)
        lines.extend(["", "  # ANI (automatic number identification) for this radio.", "  ani:"])
        for key, name in ANI_SETTINGS.items():
            write_setting(key, ("dtmfe", name), 4)
        for key, name in DTMF_SETTINGS.items():
            write_setting(key, ("dtmfe", name), 2)
    with Path(output).open("x", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")


def export_settings(image, output):
    radio = load_image(image)
    write_friendly_settings(radio, output, {"basic", "work_mode", "dtmf"})
    print(f"Exported global settings to {output}")


def export_config(image, output):
    radio = load_image(image)
    channels = []
    for number in range(1, 1000):
        memory = radio.get_memory(number)
        if memory.empty:
            continue
        power = str(memory.power)
        if power not in ("Low", "High"):
            raise ValueError(f"Memory {number}: unsupported power level {power}")
        extra_values = {item.get_name(): item.value.get_value() for item in memory.extra}
        if set(extra_values) != set(EXTRA_SETTINGS.values()):
            raise ValueError(f"Memory {number}: unsupported extra settings")
        extra = {key: extra_values[name] for key, name in EXTRA_SETTINGS.items()}
        channels.append({
            "location": number,
            "name": memory.name,
            "frequency_mhz": chirp_common.format_freq(memory.freq),
            "duplex": memory.duplex,
            "offset_mhz": chirp_common.format_freq(memory.offset),
            "tone_mode": memory.tmode,
            "tx_tone_hz": memory.rtone,
            "rx_tone_hz": memory.ctone,
            "dtcs_code": f"{memory.dtcs:03d}",
            "dtcs_polarity": memory.dtcs_polarity,
            "rx_dtcs_code": f"{memory.rx_dtcs:03d}",
            "cross_mode": memory.cross_mode,
            "mode": memory.mode,
            "skip": memory.skip == "S",
            "power_w": 1.0 if power == "Low" else 4.0,
            "extra": extra,
        })
    if not channels:
        raise ValueError("The image has no programmed channels")
    output = Path(output)
    output.mkdir()
    write_friendly_settings(radio, output / "settings.yaml", {"basic", "work_mode"})
    write_friendly_settings(radio, output / "dtmf.yaml", {"dtmf"})
    with (output / "channels.yaml").open("x", encoding="utf-8") as file:
        file.write("# Channel values exported from the radio image.\n")
        file.write("#\n# - Frequencies and offsets are quoted MHz strings.\n")
        file.write("# - See the UV-5R Mini README for all fields and allowed values.\n\n")
        file.write("channels:\n")
        for channel in channels:
            file.write("\n")
            dumped = yaml.safe_dump([channel], sort_keys=False, allow_unicode=True)
            for line in textwrap.indent(dumped, "  ").splitlines():
                if any(line.startswith(f"    {key}:") for key in (
                    "duplex", "tone_mode", "dtcs_code", "mode", "extra"
                )):
                    file.write("\n")
                file.write(line + "\n")
    with (output / "config.yaml").open("x", encoding="utf-8") as file:
        file.write("# Rebuild from the same source image to retain unexposed data.\n")
        file.write("# Paths are relative to this file.\n\n")
        file.write("version: 2\n\nsettings_files:\n  - settings.yaml\n  - dtmf.yaml\n\n")
        file.write("channel_files:\n  - channels.yaml\n")
    print(f"Exported {len(channels)} channels to {output}")


def apply_settings(radio, desired):
    supported = dict(walk_settings(radio.get_settings()))
    requested = dict(flatten_settings(desired, supported))
    unknown = set(requested) - set(supported)
    if unknown:
        raise ValueError(f"Unknown settings: {sorted('.'.join(p) for p in unknown)}")
    changed = []
    expected = {}
    for path, requested_value in requested.items():
        setting = supported[path]
        value = setting.value
        if isinstance(value, RadioSettingValueBoolean):
            if type(requested_value) is not bool:
                raise ValueError(f'{"/".join(path)} must be true or false')
        elif isinstance(value, (RadioSettingValueList, RadioSettingValueString)):
            if not isinstance(requested_value, str):
                raise ValueError(f'{"/".join(path)} must be a quoted string')
        if not value.get_mutable() and requested_value != value.get_value():
            raise ValueError(f'{"/".join(path)} is read-only')
        if requested_value != value.get_value():
            value.set_value(requested_value)
            changed.append(setting)
        expected[path] = value.get_value()
    if changed:
        radio.set_settings(changed)
    actual = dict(walk_settings(radio.get_settings()))
    for path, value in expected.items():
        if actual[path].value.get_value() != value:
            raise ValueError(f'Setting {"/".join(path)} did not round-trip')
    return len(changed)


def apply_channel_extra(radio, number, desired):
    memory = radio.get_memory(number)
    supported = {item.get_name(): item for item in memory.extra}
    unknown = set(desired) - set(supported)
    if unknown:
        raise ValueError(f"Memory {number}: unknown extra settings {sorted(unknown)}")
    expected = {}
    for name, requested in desired.items():
        value = supported[name].value
        if isinstance(value, RadioSettingValueBoolean) and type(requested) is not bool:
            raise ValueError(f"Memory {number}: {name} must be true or false")
        if isinstance(value, (RadioSettingValueList, RadioSettingValueString)):
            if not isinstance(requested, str):
                raise ValueError(f"Memory {number}: {name} must be a quoted string")
        if not value.get_mutable() and requested != value.get_value():
            raise ValueError(f"Memory {number}: {name} is read-only")
        if requested != value.get_value():
            value.set_value(requested)
        expected[name] = value.get_value()
    if desired:
        radio.set_memory(memory)
    actual = {item.get_name(): item.value.get_value() for item in radio.get_memory(number).extra}
    for name, value in expected.items():
        if actual[name] != value:
            raise ValueError(f"Memory {number}: extra setting {name} did not round-trip")


def load_image(path):
    radio = directory.get_radio_by_image(str(path))
    cls = chirp_cli.RADIOS[MODEL]
    if not isinstance(radio, cls) or (radio.VENDOR, radio.MODEL) != (cls.VENDOR, cls.MODEL):
        raise ValueError(f"{path} is not a UV-5R Mini image")
    return cls(str(path))


def save_new_image(radio, path):
    path = Path(path)
    if path.suffix.lower() != ".img":
        raise ValueError("Image filenames must end in .img")
    with path.open("xb"):
        pass
    try:
        radio.save_mmap(str(path))
    except Exception:
        path.unlink()
        raise


def open_port(path):
    cls = chirp_cli.RADIOS[MODEL]
    return serialtrace.SerialTrace(
        port=path, baudrate=cls.BAUD_RATE, timeout=0.5, write_timeout=2
    )


def download(port, output):
    with open_port(port) as serial:
        radio = chirp_cli.RADIOS[MODEL](serial)
        radio.status_fn = lambda status: None
        radio.sync_in()
        save_new_image(radio, output)
    print(f"Downloaded {output}")


def prepare(image, config_path, output, ani_code=None):
    memories, settings = load_config(config_path)
    if ani_code is not None:
        dtmf = settings.setdefault("dtmfe", {})
        if not isinstance(dtmf, dict):
            raise ValueError("Settings group dtmfe must be a mapping")
        dtmf["ani.code"] = ani_code
    radio = load_image(image)
    source_features = radio.get_features()
    original_channels = {}

    for number in range(1, 1000):
        original = radio.get_memory(number)
        if not original.empty:
            original_channels[number] = (
                repr(original),
                radio._get_raw_memory(number).get_raw(),
            )
            empty = chirp_common.Memory()
            empty.number = number
            empty.empty = True
            radio.set_memory(empty)

    for source_mem, extra in memories:
        number = source_mem.number
        memory = import_logic.import_mem(radio, source_features, source_mem)
        for field in ("name", "freq", "duplex", "offset", "tmode", "mode", "skip"):
            if getattr(memory, field) != getattr(source_mem, field):
                raise ValueError(f"Memory {number}: {field} would change during import")
        if chirp_common.split_tone_encode(memory) != chirp_common.split_tone_encode(source_mem):
            raise ValueError(f"Memory {number}: tone would change during import")
        radio.set_memory(memory)
        apply_channel_extra(radio, number, extra)
        actual = radio.get_memory(number)
        for field in ("name", "freq", "duplex", "offset", "tmode", "mode", "skip"):
            if getattr(actual, field) != getattr(memory, field):
                raise ValueError(f"Memory {number}: {field} changed during import")
        if chirp_common.split_tone_encode(memory) != chirp_common.split_tone_encode(actual):
            raise ValueError(f"Memory {number}: tone changed during import")
        if str(actual.power) != str(memory.power):
            raise ValueError(f"Memory {number}: power changed during import")
        previous = original_channels.get(number)
        if previous and repr(actual) == previous[0]:
            radio._get_raw_memory(number).set_raw(previous[1])

    changed = apply_settings(radio, settings)
    save_new_image(radio, output)
    print(
        f"Prepared {output} with {len(memories)} channels; all others cleared; "
        f"{changed} global settings changed"
    )


def parse_ani_code(value):
    if not re.fullmatch(r"[0-9]{0,5}", value):
        raise argparse.ArgumentTypeError("ANI code must contain at most 5 digits")
    return value


def upload(port, image):
    load_image(image)
    with open_port(port) as serial:
        radio = chirp_cli.RADIOS[MODEL](serial)
        radio.load_mmap(str(image))
        radio.status_fn = lambda status: None
        radio.sync_out()
    print(f"Uploaded {image}")


def list_memories(image):
    radio = load_image(image)
    for number in range(1, 1000):
        memory = radio.get_memory(number)
        if not memory.empty:
            print(memory)


def verify(expected, actual, raw=False):
    left, right = load_image(expected), load_image(actual)
    errors = []
    mismatches = [
        number
        for number in range(1, 1000)
        if repr(left.get_memory(number)) != repr(right.get_memory(number))
    ]
    if mismatches:
        errors.append(f"Channel mismatches: {mismatches}")
    left_settings = {p: s.value.get_value() for p, s in walk_settings(left.get_settings())}
    right_settings = {p: s.value.get_value() for p, s in walk_settings(right.get_settings())}
    settings_mismatches = [
        "/".join(path)
        for path in sorted(set(left_settings) | set(right_settings))
        if path not in left_settings
        or path not in right_settings
        or left_settings[path] != right_settings[path]
    ]
    if settings_mismatches:
        errors.append(f"Global setting mismatches: {settings_mismatches}")
    if raw:
        before = left.get_mmap().get_packed()
        after = right.get_mmap().get_packed()
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        count = len(changed) + abs(len(before) - len(after))
        if count:
            offsets = ", ".join(f"0x{i:04x}" for i in changed[:10])
            errors.append(f"Radio memory differs in {count} bytes; first offsets: {offsets}")
    if errors:
        raise ValueError("; ".join(errors))
    result = f"All 999 channel slots and {len(left_settings)} global settings match"
    if raw:
        result += f"; all {len(before)} radio memory bytes match"
    print(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("download", help="download to a new .img file")
    sub.add_argument("port")
    sub.add_argument("output")
    sub = commands.add_parser("prepare", help="prepare an image from linked YAML files")
    sub.add_argument("image")
    sub.add_argument("config")
    sub.add_argument("output")
    sub.add_argument(
        "--ani-code",
        type=parse_ani_code,
        help="override the YAML ANI code with up to 5 digits (quote leading zeros)",
    )
    sub = commands.add_parser("export-settings", help="export global settings to a new YAML file")
    sub.add_argument("image")
    sub.add_argument("output")
    sub = commands.add_parser("export-config", help="export channels and settings to a new directory")
    sub.add_argument("image")
    sub.add_argument("output")
    sub = commands.add_parser("upload", help="upload an existing .img file")
    sub.add_argument("port")
    sub.add_argument("image")
    sub = commands.add_parser(
        "logo", help="experimental startup-image prototype (dry run by default)"
    )
    sub.add_argument("bitmap", help="128x128 or 128x138 uncompressed 24-bit BMP")
    sub.add_argument("--port", help="serial port, required for writing")
    sub.add_argument("--backup", help="new .img backup path, required for writing")
    sub.add_argument("--write", action="store_true", help="enable experimental flash write")
    sub.add_argument("--confirm-experimental", help='must be "ERASE" for writing')
    sub = commands.add_parser("list", help="list channels in an image")
    sub.add_argument("image")
    sub = commands.add_parser("verify", help="compare channels and global settings in two images")
    sub.add_argument("--raw", action="store_true", help="also compare raw radio memory bytes")
    sub.add_argument("expected")
    sub.add_argument("actual")
    args = parser.parse_args()
    try:
        if args.command == "download":
            download(args.port, args.output)
        elif args.command == "prepare":
            prepare(args.image, args.config, args.output, args.ani_code)
        elif args.command == "export-settings":
            export_settings(args.image, args.output)
        elif args.command == "export-config":
            export_config(args.image, args.output)
        elif args.command == "upload":
            upload(args.port, args.image)
        elif args.command == "logo":
            import logo

            payload = logo.prepare_bitmap(args.bitmap)
            print(
                f"Experimental: convert BMP to 128x128 RGB565 (centre-crop if needed); "
                f"{len(payload)} bytes in {len(payload) // logo.CHUNK_SIZE} blocks."
            )
            if args.write:
                if not args.port or not args.backup or args.confirm_experimental != "ERASE":
                    raise ValueError('Writing requires --port, --backup and --confirm-experimental ERASE')
                if Path(args.backup).exists() or Path(args.backup).suffix.lower() != ".img":
                    raise ValueError("Backup must be a new .img file")
                print("WARNING: experimental protocol; image flash is not backed up by CHIRP.")
                download(args.port, args.backup)
                print("Waiting for the radio to leave programming mode...")
                time.sleep(20)
                logo.flash(args.port, payload)
                print("Experimental sequence sent; logo and flash integrity are not verified.")
            elif args.confirm_experimental is not None or args.backup is not None:
                raise ValueError("--backup and --confirm-experimental require --write")
            else:
                print("Dry run only; no serial port opened and no data written.")
        elif args.command == "list":
            list_memories(args.image)
        elif args.command == "verify":
            verify(args.expected, args.actual, args.raw)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
