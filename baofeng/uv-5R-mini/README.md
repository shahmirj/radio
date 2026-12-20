# Baofeng UV-5R Mini

This directory contains a CHIRP plan for the Baofeng UV-5R Mini:

- `config.yaml`: main configuration, channel defaults and linked file paths.
- `channels/*.yaml`: channel groups, with comments explaining their purpose.
- `settings.yaml`: basic and direct-tuning settings.
- `dtmf.yaml`: signalling settings and numbered signal codes.
- `radio`: commands for this radio, using the installed CHIRP driver.
- `logo.py`: experimental startup-image protocol used by `radio logo`.
- `printer.py`: printable channel-plan documents.
- `backups/*.img`: original backups for each radio, intended to be committed.
- `.backups/*.img`: local, Git-ignored test backups and prepared images.
- `channels.csv`: legacy reference only; editing it does **not** affect YAML preparation.

The Mini has 999 channel locations. The YAML is a **proposed complete channel
list**, not a radio image. Preparing it with the commands below clears all
other channel locations in the new image, but starts from your own backup to
retain data not represented in YAML. It applies the linked settings files;
the snapshots can therefore overwrite settings changed on the radio since
they were exported. It does not modify the backup.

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

## Print the channel plan

Generate an HTML page from the linked YAML files without connecting a radio:

```sh
CHIRP_PYTHON="$(pipx environment --value PIPX_LOCAL_VENVS)/chirp/bin/python"
"$CHIRP_PYTHON" baofeng/uv-5R-mini/printer.py --output html --file channel-plan-new.html
```

Open `channel-plan-new.html` in a browser. Each source file has its own table,
headed by its lowest channel number and group name. The tables show every channel
field and description; scroll the page horizontally to see all columns. A left arrow
indicates receive-only; a two-way arrow indicates simplex. Grey text marks
inherited defaults or unspecified values. Unspecified extra settings can depend on the
source image or driver, so they are shown as dashes rather than assumed.
Hover over a cell or icon for details. Google Material Symbols are embedded in
the HTML, so the page works offline; their Apache 2.0 licence is in an HTML
comment. A legend and multi-column guide appear below the tables. In print
preview, page breaks follow the ISS and PMR446 groups.

Tone and code fields can be inactive depending on the selected tone mode. The
table shows the YAML plan, not necessarily what is currently on a radio.

The output file must be new. Without `--file`, HTML is written to standard
output; pass another `config.yaml` as a positional argument to print a
different plan.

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

3. Review and edit the YAML files in a text editor. `settings.yaml` and
   `dtmf.yaml` are snapshots of the radio's global settings. To export all
   settings from a different backup into one new file:

   ```sh
   "$RADIO" export-settings "$BACKUPS/before.img" "$DIR/fresh-settings.yaml"
   ```

   Review that file before linking it. To use it **instead of** the existing
   settings snapshot, replace the `settings_files` entries in `config.yaml`
   with `fresh-settings.yaml`. Do not link both snapshots: duplicate settings
   are rejected.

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
`channels.yaml`, `settings.yaml` and `dtmf.yaml`:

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

### Experimental startup images

**Unverified:** this uses an inferred protocol from the
[UV-5R Mini Boot Image Tool](https://github.com/Catbuttes/UV5R-Mini-Boot-image-Tool/blob/e39fc7bb1c0a2453b026312972899c211d355a79/app/core.py),
whose author recommends testing only on expendable hardware. It erases a flash
region; the address, acknowledgements and recovery procedure are not verified
here. A CHIRP backup does **not** contain the complete firmware or necessarily
the original startup picture. A failed write could leave the radio unusable.
Baofeng CPS is the documented alternative. The two radios displayed their
custom pictures after using this prototype, but that does not verify its flash
layout or recovery procedure.

Run the following from the workspace root, with `RADIO`, `PORT` and `BACKUPS`
set as in the download section. Use new backup and export names every time.

1. Prepare a square image. `img/Radio1.png` and `img/Radio2.png` are the
   source images; `img/Radio1_128x128.bmp` and `img/Radio2_128x128.bmp` are
   ready to upload. To make
   another BMP from a square PNG, use Python with Pillow installed in a
   separate environment (`python3 -m venv /tmp/radio-image-venv` and
   `/tmp/radio-image-venv/bin/pip install Pillow`):

   ```sh
   /tmp/radio-image-venv/bin/python - <<'PY'
   from PIL import Image

   with Image.open("img/Radio1.png") as source:
       if source.width != source.height:
           raise ValueError("Crop the source image to a square first")
       rgba = source.convert("RGBA")
       background = Image.new("RGBA", rgba.size, "white")
       background.alpha_composite(rgba)
       bitmap = background.convert("RGB").resize((128, 128), Image.Resampling.LANCZOS)
       with open("img/new-logo_128x128.bmp", "xb") as output:
           bitmap.save(output, format="BMP")
   PY
   ```

   The command refuses to overwrite an existing BMP. Transparent pixels are
   composited on white. The prototype accepts uncompressed 24-bit BMPs sized
   128 × 128 or 128 × 138. It converts 128 × 128 pixels to RGB565; for a
   128 × 138 BMP, it first crops five rows from the top and bottom.

2. Connect and power on the intended radio. Download a fresh backup and
   inspect its ANI and startup display in the exported settings:

   ```sh
   "$RADIO" download "$PORT" "$BACKUPS/before-logo-check.img"
   "$RADIO" export-settings "$BACKUPS/before-logo-check.img" "$BACKUPS/before-logo-settings.yaml"
   ```

   Check `dtmf.ani.code`: radio 1 uses `100`, radio 2 uses `101`. Do not
   proceed if it is not the expected radio. Check `basic.power_on_display`
   as well. If the radio does not respond, power-cycle it and allow it time
   to restart before retrying with a new filename.

3. Check the bitmap without opening the serial port, then power-cycle the
   radio before the experimental upload. Select the BMP for the connected
   radio and wait for it to restart:

   ```sh
   "$RADIO" logo img/Radio1_128x128.bmp
   "$RADIO" logo img/Radio1_128x128.bmp --port "$PORT" --backup "$BACKUPS/before-logo-flash.img" \
     --write --confirm-experimental ERASE
   ```

   The command downloads another fresh CHIRP backup and waits 20 seconds
   before the experimental handshake. It requires `--write`,
   `--confirm-experimental ERASE`, a port and a new backup path. Responses
   are checked for framing and checksum, but their status meaning is unknown.
   The startup image cannot be read back: a completed transfer does not prove
   success. Do not disconnect or switch off the radio during a transfer.

4. The logo command does not change `power_on_display`; it must be `"LOGO"`
   for the picture to appear. If the backup already has that setting, skip to
   the next step. Otherwise, make a proposed image from the fresh backup
   **without using the shared YAML snapshots**:

   ```sh
   "$RADIO" verify --raw "$BACKUPS/before-logo-check.img" "$BACKUPS/before-logo-flash.img"
   "$RADIO" export-config "$BACKUPS/before-logo-flash.img" "$BACKUPS/logo-config"
   ```

   Edit only `basic.power_on_display` in `$BACKUPS/logo-config/settings.yaml`
   to `"LOGO"`, then prepare and review:

   ```sh
   "$RADIO" prepare "$BACKUPS/before-logo-flash.img" "$BACKUPS/logo-config/config.yaml" "$BACKUPS/show-logo.img"
   "$RADIO" verify "$BACKUPS/before-logo-flash.img" "$BACKUPS/show-logo.img"
   ```

   The last command exits with an expected mismatch: only
   `basic/settings.powerondistype` should be listed. Stop if anything else
   differs. Then upload the proposed image:

   ```sh
   "$RADIO" upload "$PORT" "$BACKUPS/show-logo.img"
   ```

   This preserves the exported ANI instead of applying the shared DTMF
   snapshot. A later preparation from shared YAML applies whatever startup
   display setting that YAML contains.

5. Power-cycle the radio and visually check the picture. After it restarts,
   download and verify its channels, settings and radio memory against the
   appropriate image (`show-logo.img` if the display setting was changed,
   otherwise `before-logo-flash.img`):

   ```sh
   "$RADIO" download "$PORT" "$BACKUPS/after-logo.img"
   "$RADIO" verify --raw "$BACKUPS/show-logo.img" "$BACKUPS/after-logo.img"
   ```

   Readback does not verify the picture itself. If the radio does not
   respond, wait longer or power-cycle it before retrying the download.

For general CHIRP CLI help or inspection of an existing image:

```sh
CHIRP_TESTENV=1 chirpc --help
CHIRP_TESTENV=1 chirpc --list-radios
CHIRP_TESTENV=1 chirpc --mmap=baofeng/uv-5R-mini/.backups/before.img --list-mem
```

## Radio terms and abbreviations

- **PTT (push-to-talk):** the button held while speaking. **TX** means
  transmit; **RX** means receive.
- **VFO (variable frequency oscillator):** direct frequency-tuning mode.
  **MR (memory recall):** mode for selecting saved channel memories.
- **DTMF (dual-tone multi-frequency):** pairs of audible tones used to send
  digits, like telephone keypad tones. Radios can use these for signalling.
- **ANI (automatic number identification):** an identifier that compatible
  equipment may decode from a signalling transmission. It is not a displayed
  name or a replacement for speaking your amateur callsign.
- **PTT-ID:** an identifier sent using signalling around a transmission.
  **BOT (beginning of transmission)** means when PTT is pressed;
  **EOT (end of transmission)** means when it is released.
- **CTCSS (continuous tone-coded squelch system):** a low-frequency tone used
  for selective squelch or repeater access. **DCS (digital-coded squelch)**,
  called **DTCS** by CHIRP, uses a digital code for a similar purpose.
  **TSQL** means tone squelch. These do not make a conversation private.
- **FM (frequency modulation)** and **AM (amplitude modulation):** ways to
  transmit audio over radio. **NFM** is narrowband FM, using less bandwidth
  than wide FM.
- **VOX (voice-operated transmit):** starts transmitting when the microphone
  detects speech, instead of requiring a PTT button press.
- **BCL (busy-channel lockout):** a setting intended to prevent transmitting
  while the channel is busy. **FHSS (frequency-hopping spread spectrum):** a
  driver setting labelled for frequency hopping; check the radio's behaviour
  and local rules before use.
- **KB** means keypad; **ID** means identifier; **QT** refers to tone
  squelch. **PMR446** means the 446 MHz personal mobile radio service.
- **Hz (hertz), kHz (kilohertz), MHz (megahertz):** units of frequency.
  **ms** means milliseconds and **W** means watts, a unit of power.

A **simplex** channel uses the same frequency to transmit and receive. A
**repeater** receives on one frequency and retransmits on another to extend
coverage. A **net** is an organised on-air gathering.

## YAML format

`config.yaml` links one or more `settings_files` and `channel_files`. All
paths are relative to `config.yaml` and must resolve inside its directory.
Each channel file contains a `channels` list; locations must be unique across
all files. `defaults` in the manifest applies to every channel and individual
entries override it. Duplicate keys, settings and channel locations are errors.

The version 2 settings files use readable names:

- `basic` contains settings such as `dual_watch` and `squelch`.
- `work_mode.a` and `work_mode.b` contain the two direct-tuning displays.
- `dtmf` contains signalling, including `ani` and `signal_codes`.

The files document each field's meaning and allowed values. Quote strings
such as `"On"`, `"Off"` and codes with leading zeros; use unquoted `true` or
`false` for booleans. Omit a setting to retain its value from the input image.
Unknown settings and invalid values are rejected. A settings snapshot may
contain radio IDs or signalling codes; review it before sharing.

For example, `dtmf.yaml` contains a list of explicitly numbered slots:

```yaml
dtmf:
  signal_codes:
    - slot: 1
      code: "101"
      name: "Example"
  ani:
    code: "100"
    send: "Both"
```

`slot` is a unique integer from 1 to 20; `code` and `name` are strings.
Slots can be listed in any order, and omitted slots or fields retain their
values from the source image. `ani.code` is a separate radio identifier;
`--ani-code` overrides it only for the prepared image. The driver documents a
maximum of three digits for signal codes even though its string field accepts
up to five. Signal-code names have a 10-byte GB2312 storage limit; non-ASCII
characters can use multiple bytes. `send` selects `"Off"`, `"BOT"`, `"EOT"`
or `"Both"`.

The helper translates these names to CHIRP's driver identifiers. Existing
version 1 manifests and their original driver-key settings remain readable;
new exports use version 2. Settings not exposed by the driver cannot be
exported or edited here.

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
| `busy_channel_lockout` | `true`, `false` | Busy-channel lockout. |
| `ptt_id` | `"Off"`, `"BOT"`, `"EOT"`, `"Both"` | Send the selected PTT-ID at the beginning or end of transmission, both, or neither. |
| `signal_code` | Quoted `"1"`–`"20"` | Select a programmed DTMF signal code. |
| `receive_dtmf` | `true`, `false` | Enable receive DTMF signalling. |
| `frequency_hopping` | `true`, `false` | Enable the driver's FHSS setting; verify local rules before using it. |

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
