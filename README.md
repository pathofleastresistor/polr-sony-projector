# PoLR Sony Projector

[![HACS: Default](https://img.shields.io/badge/HACS-Default-orange.svg)](https://github.com/hacs/integration)

A Home Assistant integration that controls a Sony home cinema projector over the
network. It is a rewrite of the `sony_projector` integration in Home
Assistant Core, which is set up in YAML and gives up for good if the projector
or network is down when Home Assistant starts.

| | Core `sony_projector` | This integration |
| --- | --- | --- |
| Controls | Power | Power, input, picture settings, HDMI settings, remote keys |
| Reports | Power | Power, video signal and its format, lamp hours, problems |
| Setup | YAML | UI, with a reconfigure step |
| Projector offline at startup | Tries once, then no switch until a restart | Switch is there as `unavailable`, and recovers within about 30 seconds |
| Connection drops | One failed request is an error | Tries 3 times before going `unavailable` |
| Failed command | Python error in the log | Readable error in the UI and automation trace |
| New IP address | Edit YAML and restart | Followed automatically when Home Assistant sees it on the network |
| Library | pySDCP, blocking | Built-in async client, no dependencies |

## Supported devices

Developed against a VPL-VW295ES. Other Sony projectors with SDCP over TCP port
53484 should work if they report a MAC address and serial number.

## What it adds

One device, with its model and serial number, and these entities:

| Entity | On by default | Off by default |
| --- | --- | --- |
| Switch | Power, blank picture | Reality Creation, input lag reduction |
| Select | Input, picture preset, aspect ratio, HDR, Motionflow, lamp control, signal format of each HDMI input | Contrast enhancer, color temperature, color space, gamma correction, noise reduction, dynamic range of each HDMI input |
| Number | | Contrast, brightness, color, hue, sharpness |
| Sensor | Lamp hours, signal format | |
| Binary sensor | Problem, video signal | Signal warning |
| Remote | Remote | |

The power switch is on while the projector is on or starting up, and off in
standby and while cooling down. The state is polled every 30 seconds, so using
the projector's own remote shows up within that time. Entities that are turned
off are not polled.

Settings can only be read and changed while the projector is on, and are
`unavailable` otherwise. The same goes for settings that your model doesn't have,
or that don't apply to the current picture. Picture settings belong to the
selected picture preset.

### Video signal

**Video signal** is `on` (Connected) while the projector receives a picture it can
show on the selected input, and `off` (Disconnected) when it doesn't. It is checked
every 5 seconds. While the projector is off, starting up or cooling down it is
`unavailable`, so turning the projector off never looks like a lost signal.

**Signal format** has the resolution and refresh rate, such as `3840x2160/60p`.

The signal also drops for a moment when the input or format changes, so wait a
little before acting on it:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.projector_video_signal
    from: "on"
    to: "off"
    for: "00:00:10"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: The projector lost its picture.
```

Each HDMI input also has a **signal format** setting, like the projector's own
menu: Enhanced allows the highest formats, and Standard makes the source send a
lighter signal, which can help with a cable or converter that is at its limit.

These entities use a second protocol, ADCP on TCP port 53595. They appear once the
projector has been on and has reported its signal. If they don't:

- Turn on ADCP on the projector's web page, and allow Home Assistant's address if
  it limits which hosts may connect.
- Most projectors ask for a password. It is the one for the web page. Enter it
  with **Reconfigure** on the integration.

Everything else works without ADCP.

### Remote keys

```yaml
action: remote.send_command
target:
  entity_id: remote.projector_remote
data:
  command: [menu, down, enter]
```

Keys: `menu`, `up`, `down`, `left`, `right`, `enter`, `reset`, `input`,
`picture_muting`, `aspect_ratio`, `picture_preset`, `motionflow`, `contrast_up`,
`contrast_down`, `brightness_up`, `brightness_down`. The projector doesn't confirm
key presses, so prefer the other entities where there is one.

## Install

Needs Home Assistant 2026.12 or newer.

1. Open the integration in [HACS](https://hacs.xyz) with this button, or search for
   **PoLR Sony Projector** in HACS. Download it, and restart Home Assistant.

   [![Open this repository in HACS on your Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=pathofleastresistor&repository=polr-sony-projector&category=integration)

   Without HACS, copy `custom_components/polr_sony_projector` to
   `custom_components/` in the Home Assistant configuration folder instead.
2. Go to **Settings > Devices & services > Add integration**, choose **PoLR Sony
   Projector**, and enter the projector's IP address or hostname. The projector
   has to be reachable for this step only.

### Moving from the core integration

Automations keep working as long as the new switch gets the old entity ID.

1. Remove the `platform: sony_projector` block from `configuration.yaml` before
   the restart in step 1 above.
2. After step 2, rename the new switch's entity ID to the old one, such as
   `switch.projector`.

To go back, delete the integration in the UI, restore the YAML, and restart.

## Remove

Delete it under **Settings > Devices & services**, then remove it in HACS (or
delete the `custom_components/polr_sony_projector` folder) and restart.

## Limitations

- An option may be listed that your model or the current picture doesn't support.
  Choosing it shows an error and changes nothing. The VPL-VW295ES rejected
  Stretch, Impulse, Combination, and BT.2020 when tested.
- No lens controls.
- The switch shows a command's result right away. If the projector accepts a
  command but doesn't act on it, the switch corrects itself at the next poll.

## Security

- SDCP has no password and no encryption. Anything that can reach the projector on
  your network can control it, with or without this integration. Don't expose the
  projector to the internet, and consider limiting which devices can reach it.
- An ADCP password is sent as a SHA-256 digest, never as plain text. A device that
  poses as the projector could still try to guess the password from that, so use
  one that you don't use anywhere else.
- Home Assistant stores the password in its configuration folder without
  encryption, as it does for other integrations. Diagnostics leave it out.
- The integration only connects to the projector. It has no dependencies, and
  sends nothing to the internet.

## Troubleshooting

If the switch is `unavailable`, check that the projector has power and network,
and that SDCP control is enabled in its network settings. If the address changed,
use **Reconfigure** on the integration. Diagnostics can be downloaded from the
same menu.

## Develop

```sh
uv venv -p 3.14 .venv
uv pip install -r requirements_test.txt \
  -c https://raw.githubusercontent.com/home-assistant/core/2026.12.3/homeassistant/package_constraints.txt
.venv/bin/pytest && .venv/bin/ruff check . && .venv/bin/mypy custom_components
```

`tests/fake_projector.py` also runs on its own, to try the integration without a
projector.

## License

Apache 2.0, like Home Assistant Core. Protocol constants come from
[pySDCP](https://github.com/Galala7/pySDCP) (MIT), and were checked against
[openHAB's Sony projector binding](https://github.com/openhab/openhab-addons/tree/main/bundles/org.openhab.binding.sonyprojector)
and [ha-sony-vpl](https://github.com/sl1288/ha-sony-vpl). The notes on ADCP in
[sony-adcp](https://github.com/johnmschoonover/sony-adcp) (MIT) were a great help.
