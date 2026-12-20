#!/usr/bin/env python3
"""Render the configured channel plan as a printable document."""

import argparse
from functools import lru_cache
from html import escape
from pathlib import Path
import sys

import radio
import yaml


COLUMNS = (
    ("location", "Channel"),
    ("name", "Name"),
    ("frequency_mhz", "RX"),
    ("duplex", "Duplex"),
    ("offset_mhz", "Offset"),
    ("mode", "Mode"),
    ("tone_mode", "Tone mode"),
    ("tx_tone_hz", "TX tone"),
    ("rx_tone_hz", "RX tone"),
    ("dtcs_code", "DTCS"),
    ("rx_dtcs_code", "RX DTCS"),
    ("dtcs_polarity", "DTCS polarity"),
    ("cross_mode", "Cross mode"),
    ("skip", "Skip scan"),
    ("power_w", "Power"),
    ("busy_channel_lockout", "Busy lockout"),
    ("ptt_id", "PTT ID"),
    ("signal_code", "Signal code"),
    ("receive_dtmf", "RX DTMF"),
    ("frequency_hopping", "FHSS"),
    ("comment", "Comment"),
)
COLUMN_WIDTHS = {
    "location": 76,
    "name": 130,
    "frequency_mhz": 146,
    "duplex": 65,
    "offset_mhz": 146,
    "mode": 55,
    "tone_mode": 60,
    "tx_tone_hz": 80,
    "rx_tone_hz": 80,
    "dtcs_code": 55,
    "rx_dtcs_code": 55,
    "dtcs_polarity": 70,
    "cross_mode": 106,
    "skip": 53,
    "power_w": 65,
    "busy_channel_lockout": 72,
    "ptt_id": 54,
    "signal_code": 56,
    "receive_dtmf": 55,
    "frequency_hopping": 55,
}
CENTERED_COLUMNS = {key for key, _ in COLUMNS} - {"name", "comment"}
UNITS = {
    "frequency_mhz": "MHz",
    "offset_mhz": "MHz",
    "tx_tone_hz": "Hz",
    "rx_tone_hz": "Hz",
    "power_w": "W",
}
EXTRA_KEYS = set(radio.EXTRA_SETTINGS)
ICON_DIR = Path(__file__).with_name("assets") / "material-symbols"
ICON_NAMES = {"arrow_back", "sync_alt", "block", "check_circle", "cancel"}
GROUP_LABELS = {
    "common": "Common",
    "repeaters": "Repeaters",
    "iss": "ISS",
    "misc": "Miscellaneous",
    "pmr446": "PMR446",
}


def load_channels(path):
    path = Path(path).resolve()
    radio.load_config(path)
    config = radio.read_yaml(path)
    defaults = radio.DEFAULTS | config.get("defaults", {})
    channels = []
    for filename in config["channel_files"]:
        document = radio.read_yaml(radio.linked_file(path.parent, filename))
        for channel in document["channels"]:
            extra = channel.get("extra", {})
            if config["version"] == 1:
                reverse = {value: key for key, value in radio.EXTRA_SETTINGS.items()}
                extra = {reverse.get(key, key): value for key, value in extra.items()}
            channels.append({
                **defaults,
                **channel,
                **{key: extra.get(key) for key in EXTRA_KEYS},
                **{f"extra:{key}": value for key, value in extra.items() if key not in EXTRA_KEYS},
                "group": Path(filename).stem,
                "_explicit": (
                    set(channel) | (set(extra) & EXTRA_KEYS) | {"group"}
                    | {f"extra:{key}" for key in extra if key not in EXTRA_KEYS}
                ),
                "_plan_defaults": set(config.get("defaults", {})),
            })
    return sorted(channels, key=lambda channel: channel["location"])


def display(value):
    if isinstance(value, dict):
        return "; ".join(f"{key}: {display(item)}" for key, item in value.items())
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return ""
    return str(value)


@lru_cache(maxsize=None)
def icon_svg(name):
    if name not in ICON_NAMES:
        raise ValueError(f"Unknown icon: {name}")
    return (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")


def icon(name, label):
    label = escape(label, quote=True)
    return (
        f'<span class="material-symbol" role="img" '
        f'aria-label="{label}" title="{label}">{icon_svg(name)}</span>'
    )


def cell_content(key, value):
    if key == "duplex" and value == "off":
        return icon("arrow_back", "Receive-only; transmit disabled")
    if key == "duplex" and value == "":
        return icon("sync_alt", "Simplex")
    if key == "skip" and isinstance(value, bool):
        return icon("block", "Skipped during scans") if value else icon("check_circle", "Included in scans")
    if isinstance(value, bool):
        return icon("check_circle", "True") if value else icon("cancel", "False")
    text = display(value)
    if key == "cross_mode":
        text = text.replace("->", "→")
    if text and key in UNITS:
        return f'<span class="measurement">{escape(text)}&nbsp;{UNITS[key]}</span>'
    return escape(text) if text else "&mdash;"


def render_tables(channels):
    additional = sorted({key for channel in channels for key in channel if key.startswith("extra:")})
    columns = COLUMNS[:-1] + tuple((key, f"Extra: {key[6:]}") for key in additional) + COLUMNS[-1:]
    headings = "".join(
        f'<th scope="col" class="{"centered" if key in CENTERED_COLUMNS else ""}">'
        f'{escape(label)}</th>'
        for key, label in columns
    )
    widths = [COLUMN_WIDTHS.get(key, 100) for key, _ in columns[:-1]]
    total_width = sum(widths)
    comment_width = 440
    colgroup = (
        "<colgroup>" + "".join(
            f'<col style="width: {100 * width / total_width:.8f}%">'
            for width in widths
        )
        + f'<col style="width: {comment_width}px"></colgroup>'
    )
    groups = {}
    for channel in sorted(channels, key=lambda channel: channel["location"]):
        groups.setdefault(channel["group"], []).append(channel)
    sections = []
    for index, (group, members) in enumerate(groups.items(), 1):
        label = GROUP_LABELS.get(group, group.replace("_", " ").replace("-", " ").title())
        rows = []
        for channel in members:
            cells = []
            for key, _ in columns:
                explicit = key in channel["_explicit"]
                if explicit:
                    source = "Set on this channel"
                elif key in EXTRA_KEYS or key == "comment" or key.startswith("extra:"):
                    source = "Not specified in YAML"
                elif key in channel["_plan_defaults"]:
                    source = "Inherited from plan defaults"
                else:
                    source = "Inherited from tool defaults"
                classes = [key]
                if not explicit:
                    classes.append("inherited")
                if key in CENTERED_COLUMNS:
                    classes.append("centered")
                css_class = escape(" ".join(classes), quote=True)
                content = cell_content(key, channel.get(key))
                cells.append(f'<td class="{css_class}" title="{source}">{content}</td>')
            rows.append("<tr>" + "".join(cells) + "</tr>")
        group_class = "channel-group page-break-after" if group in {"iss", "pmr446"} else "channel-group"
        sections.append(
            f'<section class="{group_class}" aria-labelledby="group-{index}">\n'
            f'<h2 id="group-{index}">{members[0]["location"]} - {escape(label)}</h2>\n'
            f'<table style="min-width: {total_width + comment_width}px">{colgroup}'
            f'<thead><tr>{headings}</tr></thead><tbody>\n'
            + "\n".join(rows)
            + "\n</tbody></table></section>"
        )
    return "\n".join(sections)


def render_html(channels):
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UV-5R Mini channel plan</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; padding: 28px; color: #172539;
         font: 14px/1.5 system-ui, sans-serif; }
  header { margin: 0 0 20px; }
  h1 { margin: 0 0 4px; font-size: 25px; }
  p { margin: 5px 0; color: #46566b; }
  .legend { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; }
  .legend span { display: inline-flex; align-items: center; gap: 4px; }
  .sample { color: #78838e; font-weight: 600; }
  table { width: 100%; table-layout: fixed; border-collapse: collapse; }
  th, td { padding: 9px 6px; border: 1px solid #aeb8c3; text-align: left;
           vertical-align: middle; overflow-wrap: anywhere; }
  th { font-weight: 600; }
  .centered { text-align: center; vertical-align: middle; }
  .measurement { white-space: nowrap; }
  .channel-group h2 { margin: 28px 0 10px; font-size: 18px; }
  td.inherited { color: #78838e; }
  td.location { font-weight: 700; }
  td.comment { font-size: 12px; line-height: 1.45; }
  .material-symbol { display: inline-block; line-height: 0; vertical-align: middle; }
  .material-symbol svg { width: 20px; height: 20px; fill: currentColor; }
  .guide { margin-top: 28px; }
  .guide h2 { font-size: 18px; }
  .guide dl { columns: 4 17rem; column-gap: 2rem; }
  .guide dl > div { break-inside: avoid; margin-bottom: 16px; }
  .guide dt { font-weight: 700; }
  .guide dd { margin: 3px 0 0; color: #46566b; }
  @media print {
    .page-break-after {
      page-break-after: always;
      break-after: page;
    }
    .guide dl { columns: 2; }
  }
</style>
</head>
<body>
<header>
  <h1>UV-5R Mini channel plan</h1>
</header>
""" + render_tables(channels) + """
<section class="guide" aria-labelledby="guide-title">
  <h2 id="guide-title">Column guide</h2>
  <p>This page shows """ + str(len(channels)) + """ channels from the YAML plan, not a readback from
  the radio. Comments are notes for people and are not stored on the radio.</p>
  <div class="legend">
    <span><span class="sample" aria-hidden="true">Aa</span> Inherited or unspecified</span>
    <span>""" + icon("arrow_back", "Receive-only; transmit disabled") + """ Receive-only</span>
    <span>""" + icon("sync_alt", "Simplex") + """ Simplex</span>
    <span>""" + icon("block", "Skipped during scans") + """ Skip scan</span>
    <span>""" + icon("check_circle", "Included in scans or true") + """ Included / true</span>
    <span>""" + icon("cancel", "False") + """ False</span>
  </div>
  <p>Grey text is a plan or tool default, or an unspecified value. A dash means
  empty or not specified; some extra settings depend on the source image or
  driver. Hover over a cell or symbol for details. Scroll sideways to see every
  column on a narrow screen.</p>
  <dl>
    <div><dt>Channel and name</dt>
    <dd>Channel is the memory number you select on the radio. Name is a short
    label to help you identify it.</dd></div>
    <div><dt>RX, TX and frequencies</dt>
    <dd>RX means receive (listen); TX means transmit (send). RX is the frequency
    the radio listens on. MHz (megahertz) and Hz (hertz) measure frequency;
    1 MHz equals one million Hz.</dd></div>
    <div><dt>Duplex and offset</dt>
    <dd>The two-way arrow means simplex: listen and transmit on the same
    frequency. A left arrow means this channel is receive-only. A plus or minus
    sets the transmit frequency above or below RX by the offset, often for a
    repeater. Split uses the offset field as an absolute transmit frequency.</dd></div>
    <div><dt>Mode</dt>
    <dd>The kind of radio signal used. FM and NFM are frequency modulation,
    with NFM using a narrower signal. AM means amplitude modulation. Match the
    mode used by the station you want to hear.</dd></div>
    <div><dt>Tone mode and TX / RX tone</dt>
    <dd>Tone mode determines whether the radio sends a tone, listens for one,
    or uses a digital code. CTCSS (continuous tone-coded squelch system) uses
    a low-frequency tone, measured in Hz. A matching receive tone can keep the
    speaker quiet until that tone is heard. These settings are not privacy or
    encryption; tone and code values can be inactive depending on tone mode.</dd></div>
    <div><dt>DTCS and polarity</dt>
    <dd>DTCS (digital tone-coded squelch), also called DCS, uses a digital code
    instead of a tone. The radio can use separate transmit and receive codes.
    Polarity has two letters: transmit first, then receive; N is normal and R
    is reversed. Match the code and polarity used by the other station. It
    does not encrypt your conversation.</dd></div>
    <div><dt>Cross mode</dt>
    <dd>When tone mode is Cross, the left side of the arrow is what you send
    and the right side is what you listen for. For example, Tone→DTCS sends a
    tone and listens for a digital code. An empty side means none.</dd></div>
    <div><dt>Skip scan</dt>
    <dd>When skipped, the radio passes over this channel during a scan. The
    channel can still be selected manually.</dd></div>
    <div><dt>Power</dt>
    <dd>The selected transmit power in watts (W). A higher setting generally
    uses more battery. Actual output can differ from the selected value.</dd></div>
    <div><dt>Busy lockout</dt>
    <dd>When enabled, this stops a transmission if the radio detects that the
    channel is busy, helping avoid talking over another signal.</dd></div>
    <div><dt>PTT ID and signal code</dt>
    <dd>PTT means push-to-talk. PTT ID controls whether an identifying tone
    sequence is sent at the beginning (BOT), end (EOT), both, or neither.
    Signal code selects the saved sequence to send.</dd></div>
    <div><dt>RX DTMF</dt>
    <dd>DTMF (dual-tone multi-frequency) uses telephone-style tones. This
    receive setting uses those signals when deciding whether to open the
    speaker.</dd></div>
    <div><dt>FHSS</dt>
    <dd>This is the driver's name for a proprietary privacy setting. Its
    behaviour and compatibility are unverified; do not assume encryption or
    compatibility with standard frequency hopping.</dd></div>
  </dl>
</section>
<!-- Google Material Symbols, licensed under Apache License 2.0.
""" + (ICON_DIR / "LICENSE").read_text(encoding="utf-8") + """-->
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "config", nargs="?", type=Path, default=Path(__file__).with_name("config.yaml"),
        help="channel plan config.yaml (defaults to the one next to this script)",
    )
    parser.add_argument("--output", choices=("html",), default="html", help="output format")
    parser.add_argument("--file", type=Path, help="write to a new file instead of standard output")
    args = parser.parse_args()
    try:
        output = render_html(load_channels(args.config))
        if args.file:
            with args.file.open("x", encoding="utf-8") as file:
                file.write(output)
        else:
            sys.stdout.write(output)
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
