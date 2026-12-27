# PoLR Sony Projector

A Home Assistant integration that turns a Sony home cinema projector on and off
over the network. It is a rewrite of the `sony_projector` integration in Home
Assistant Core, which is set up in YAML and gives up for good if the projector
or network is down when Home Assistant starts.

| | Core `sony_projector` | This integration |
| --- | --- | --- |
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

One device with one switch: on while the projector is on or starting up, off in
standby and while cooling down. The state is polled every 30 seconds, so using
the projector's own remote shows up within that time.

## Install

Needs Home Assistant 2026.12 or newer.

1. In [HACS](https://hacs.xyz), open the menu, choose **Custom repositories**, and
   add `https://github.com/pathofleastresistor/polr-sony-projector` with the type
   **Integration**. Download **PoLR Sony Projector**, and restart Home Assistant.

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

- Power only. No inputs, picture modes, or lamp hours.
- The protocol has no password. Anything on your network can control the
  projector, with or without this integration.
- The switch shows a command's result right away. If the projector accepts a
  command but doesn't act on it, the switch corrects itself at the next poll.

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
[pySDCP](https://github.com/Galala7/pySDCP) (MIT).
