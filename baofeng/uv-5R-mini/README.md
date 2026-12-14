# Baofeng UV-5R Mini

This directory contains a CHIRP plan for the Baofeng UV-5R Mini:

- `config.yaml`: main configuration, channel defaults and linked file paths.
- `channels/*.yaml`: channel groups, with comments explaining their purpose.
- `settings.yaml`: an editable snapshot of all settings exposed by the driver.
- `radio`: commands for this radio, using the installed CHIRP driver.
- `backups/*.img`: original backups for each radio, intended to be committed.
- `.backups/*.img`: local, Git-ignored test backups and prepared images.
- `channels.csv`: legacy reference only; editing it does **not** affect YAML preparation.

The Mini has 999 channel locations. The YAML is a **proposed complete channel
list**, not a radio image. Preparing it with the commands below clears all
other channel locations in the new image, but starts from your own backup to
retain data not represented in YAML. It applies the settings in `settings.yaml`;
the snapshot can therefore overwrite settings changed on the radio since it
was exported. It does not modify the backup.

**Transmit responsibly:** amateur transmission requires the appropriate
licence and permissions. In the UK, the UV-5R Mini generally does not meet the
equipment requirements for licence-exempt PMR446 transmission. The current
YAML nevertheless has PMR transmit enabled at the requested high-power setting;
do not transmit there unless you have an applicable legal authorisation.
To make a channel receive-only, set `duplex: "off"`.

## Installation

On macOS, with Homebrew, Python 3.10+ and Git:

```sh
brew install pipx
pipx install 'git+https://github.com/kk7ds/chirp.git'
pipx inject chirp 'PyYAML>=6,<7'
pipx ensurepath
```

Open a new terminal if `pipx ensurepath` changed your PATH. This installs the
official CHIRP Python package and `chirpc` **for your user**, usable from any
working directory. It does not install CHIRP's graphical application. To update
the package later, run `pipx upgrade chirp`. `requirements.txt` records the
additional YAML dependency. For the graphical application,
see the [official CHIRP downloads](https://chirpmyradio.com/projects/chirp/wiki/Download).

The installed `chirpc` version opens serial ports at the wrong speed for the
Mini and may return a nonzero exit status even after a clone operation. The
workspace's `radio` helper uses CHIRP's UV-5R Mini driver at its required
115200 baud. Use it for transfers instead of `chirpc --download-mmap` or
`--upload-mmap`. It finds the pipx environment with
`pipx environment --value PIPX_LOCAL_VENVS`; it sets `CHIRP_TESTENV=1` so
CHIRP does not redirect command output when run without an interactive TTY.

## Download, edit, upload and verify

Run these commands from the root of this workspace. Connect the programming
cable firmly to the powered-on radio and the Mac. Do not disconnect or switch
off the radio during a transfer. Select the **UV-5R Mini** driver, not UV-5R.

1. Find the cable port. Comparing the list before and after connecting the
   cable can help identify it.

   ```sh
   ls /dev/cu.*
   ```

   In the examples below, replace `/dev/cu.usbserial-110` with your port.
   The helper takes paths relative to your current working directory.

2. Download a fresh backup and inspect it:

   ```sh
   RADIO=baofeng/uv-5R-mini/radio
   PORT=/dev/cu.usbserial-110
   DIR=baofeng/uv-5R-mini
   BACKUPS="$DIR/.backups"
   mkdir -p "$BACKUPS"
   "$RADIO" download "$PORT" "$BACKUPS/before.img"
   "$RADIO" list "$BACKUPS/before.img"
   ```

   Choose a new filename on every run: the helper refuses to overwrite images.
   Backups may contain personal radio settings; review them before sharing or
   committing them to Git. Keep each radio's original backup in `backups/`;
   subsequent backups and prepared images go in the Git-ignored `.backups/`.

3. Review and edit the YAML files in a text editor. `settings.yaml` is a
   snapshot of the radio's global settings, exported from the latest readback
   when this configuration was created. To export a fresh snapshot from a
   different backup, use a **new filename**, review it and update `settings` in
   `config.yaml`:

   ```sh
   "$RADIO" export-settings "$BACKUPS/before.img" "$DIR/fresh-settings.yaml"
   ```

   Then prepare and review a new image:

   ```sh
   "$RADIO" prepare "$BACKUPS/before.img" "$DIR/config.yaml" "$BACKUPS/proposed.img"
   "$RADIO" list "$BACKUPS/proposed.img"
   ```

   **Every channel not in the linked YAML files is cleared in `proposed.img`.**
   The helper validates the files and imports channel and global settings
   using the Mini driver. It does not write to the radio at this step.
   Channel `comment` is review information and is not stored on the radio.

   To give another radio its own ANI code without changing the shared YAML,
   prepare from **that radio's fresh backup** with `--ani-code`:

   ```sh
   "$RADIO" prepare "$BACKUPS/before.img" "$DIR/config.yaml" "$BACKUPS/proposed.img" --ani-code 102
   ```

   The override accepts up to five digits; use `--ani-code ""` for an empty
   code and preserve any leading zeros. It changes only the prepared image,
   not the YAML or the radio. Other settings still come from the shared YAML
   snapshot. ANI transmission timing is configured separately.

4. Once you have reviewed the image and are ready to replace the radio's
   channels, upload it:

   ```sh
   "$RADIO" upload "$PORT" "$BACKUPS/proposed.img"
   ```

   An interrupted upload can leave the radio partially programmed. Keep the
   cable connected and retain the original backup.

5. Download again into a new file and compare every channel slot:

   ```sh
   "$RADIO" download "$PORT" "$BACKUPS/readback.img"
   "$RADIO" verify "$BACKUPS/proposed.img" "$BACKUPS/readback.img"
   ```

   If the radio does not respond immediately after an upload, wait a few
   seconds and retry the download; it may still be restarting.

   `verify` compares channel memories, including empty slots, and all global
   settings exposed by CHIRP. It does not compare unexposed radio data. To
   restore a backup, upload the backup image instead, then download and verify
   again.

### Check an image → YAML → image round trip

The export command creates a new directory containing `config.yaml`,
`channels.yaml` and `settings.yaml`:

```sh
"$RADIO" export-config "$BACKUPS/before.img" "$DIR/exported"
"$RADIO" prepare "$BACKUPS/before.img" "$DIR/exported/config.yaml" "$BACKUPS/rebuilt.img"
"$RADIO" verify --raw "$BACKUPS/before.img" "$BACKUPS/rebuilt.img"
cmp "$BACKUPS/before.img" "$BACKUPS/rebuilt.img"
```

`--raw` compares the complete radio memory as well as decoded channels and
settings; `cmp` also compares CHIRP's file metadata. Metadata can differ even
when radio memory matches. The source image remains necessary because YAML
does not represent every radio byte. Preparing preserves the original raw
bytes for semantically unchanged channels; changing a channel re-encodes it
and may alter unexposed bytes. A successful unchanged round trip does not
guarantee that arbitrary edits will preserve those bytes.

For general CHIRP CLI help or inspection of an existing image:

```sh
CHIRP_TESTENV=1 chirpc --help
CHIRP_TESTENV=1 chirpc --list-radios
CHIRP_TESTENV=1 chirpc --mmap=baofeng/uv-5R-mini/.backups/before.img --list-mem
```

## YAML format

`config.yaml` links a settings file and one or more channel files. All paths
are relative to `config.yaml` and must resolve inside its directory. Each
channel file contains a `channels` list; locations must be unique across all
files. `defaults` in the manifest applies to every channel and individual
entries override it. Unknown keys and duplicate YAML keys are errors.

The `settings.yaml` file groups settings by CHIRP's `basic`, `workmode` and
`dtmfe` groups. Each entry has a driver-provided description and the allowed
values or string lengths as comments. Keep keys unchanged. Quote string values
such as `"On"` and `"Off"`; use unquoted `true` or `false` for booleans. You
can omit a setting to retain its value from the input image. Unknown settings
and invalid values are rejected. Only changed settings are written to the
prepared image. Settings not exposed by the driver cannot be exported or
edited here. Settings snapshots may contain radio IDs or signalling codes;
review them before sharing or committing them.

Channel fields below describe the current UV-5R Mini driver, not every radio
CHIRP supports. `location`, `name` and `frequency_mhz` are required for each
channel; other fields may be supplied in `defaults` or per channel. Frequencies
and offsets are **quoted decimal MHz strings**. DCS codes are quoted strings
to preserve leading zeros. Quote `"off"` because YAML otherwise treats it as
a boolean.

| Key | Type and allowed values | Meaning |
|---|---|---|
| `location` | Integer `1`–`999`, unique | Radio memory number. Missing numbers become empty when preparing. |
| `name` | Text, up to 12 supported characters; `""` is allowed | Name shown on the radio; names CHIRP would change are rejected. |
| `frequency_mhz` | Quoted decimal, e.g. `"145.500000"` | Receive frequency. The driver reports receive ranges 108–135.999999, 136–174, 350–390, 400–480 and 480–520 MHz. |
| `duplex` | `""`, `"+"`, `"-"`, `split`, `"off"` | Simplex; add/subtract offset; use absolute TX frequency; or disable transmit. |
| `offset_mhz` | Quoted decimal, e.g. `"0.600000"` | Magnitude for `+`/`-`, absolute TX frequency for `split`; normally `"0.000000"` for simplex. |
| `tone_mode` | `""`, `Tone`, `TSQL`, `DTCS`, `Cross` | No tone; transmit CTCSS; CTCSS transmit/receive squelch; DCS transmit/receive; or use `cross_mode`. |
| `tx_tone_hz` | Numeric CTCSS frequency in Hz, e.g. `77.0` | Transmit tone when selected. |
| `rx_tone_hz` | Numeric CTCSS frequency in Hz, e.g. `88.5` | Receive tone when selected. |
| `dtcs_code` | Quoted three-digit standard DCS code, e.g. `"023"` | Transmit DCS code when selected. |
| `dtcs_polarity` | `NN`, `RN`, `NR`, `RR` | Transmit then receive DCS polarity: normal (`N`) or reverse (`R`). |
| `rx_dtcs_code` | Quoted three-digit standard DCS code | Receive DCS code when selected. |
| `cross_mode` | `"Tone->Tone"`, `"DTCS->"`, `"->DTCS"`, `"Tone->DTCS"`, `"DTCS->Tone"`, `"->Tone"`, `"DTCS->DTCS"` | Transmit scheme on the left, receive on the right; empty side means no tone. Used only for `Cross`. |
| `mode` | `NFM`, `FM`, `AM` | Narrow FM, FM or AM. Not every mode is usable for transmit on every frequency. |
| `skip` | `true` or `false` | `true` excludes the channel from scanning. |
| `power_w` | `1.0` or `4.0` | Selects the Mini's `Low` or `High` level, respectively; actual power can vary. |
| `comment` | Text | Review information only, not stored on the radio. |
| `extra` | Optional per-channel mapping | Driver-specific channel settings, documented below. |

`extra` is optional and can contain any of these keys. Unspecified extra
settings use the driver's defaults when the channel is written.

| Key | Values | Meaning |
|---|---|---|
| `bcl` | `true`, `false` | Busy-channel lockout. |
| `pttid` | `"Off"`, `"BOT"`, `"EOT"`, `"Both"` | Send the selected PTT-ID at the beginning or end of transmission, both, or neither. |
| `scode` | Quoted `"1"`–`"20"` | Select a programmed DTMF signal code. |
| `sqmode` | `true`, `false` | Enable receive DTMF signalling. |
| `fhss` | `true`, `false` | Enable the driver's FHSS setting; verify local rules before using it. |

For `TSQL`, CHIRP uses `rx_tone_hz` for **both** transmit and receive.
For `DTCS`, it uses `dtcs_code` for both. Use `Cross` to select different
transmit and receive tones or DCS codes. The helper rejects combinations the
driver cannot round-trip without changing their meaning.

The driver does not store per-channel tuning steps. The Mini is an analogue
radio; D-STAR fields from the former CSV are not supported. The radio's actual
transmit capabilities and permissions are narrower than its receive ranges.

Supported CTCSS values in Hz:

```text
67.0 69.3 71.9 74.4 77.0 79.7 82.5 85.4 88.5 91.5 94.8 97.4
100.0 103.5 107.2 110.9 114.8 118.8 123.0 127.3 131.8 136.5
141.3 146.2 151.4 156.7 159.8 162.2 165.5 167.9 171.3 173.8
177.3 179.9 183.5 186.2 189.9 192.8 196.6 199.5 203.5 206.5
210.7 218.1 225.7 229.1 233.6 241.8 250.3 254.1
```

Supported DCS codes:

```text
023 025 026 031 032 036 043 047 051 053 054 065 071 072 073 074
114 115 116 122 125 131 132 134 143 145 152 155 156 162 165 172 174
205 212 223 225 226 243 244 245 246 251 252 255 261 263 265 266 271 274
306 311 315 325 331 332 343 346 351 356 364 365 371
411 412 413 423 431 432 445 446 452 454 455 462 464 465 466
503 506 516 523 526 532 546 565 606 612 624 627 631 632 654 662 664
703 712 723 731 732 734 743 754
```

For example, `GB3PY` receives on 430.900 MHz and transmits on 438.500 MHz:
`frequency_mhz: "430.900000"`, `duplex: "+"`, `offset_mhz: "7.600000"`,
`tone_mode: Tone`, `tx_tone_hz: 77.0`. A simplex channel has `duplex: ""`,
`tone_mode: ""` and `offset_mhz: "0.000000"`.
