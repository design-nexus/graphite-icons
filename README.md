# Graphite

Run `./install.sh` in the NyxOS desktop session. Requires Python, Pillow, NumPy,
PyGObject, GdkPixbuf, librsvg and the user systemd session. Select Graphite
or Etched in Settings or run `graphite-icons look etched` / `graphite-icons look graphite`.
The theme hook reads Omarchy colors.toml. The user path unit watches desktop
entries and the Nyx tool catalog. Run `graphite-icons refresh` after replacing artwork
without changing a desktop entry. `graphite-icons status` lists fallback IDs.

## Adding artwork

Place a 64-unit SVG in curated/ named after the lowercase desktop icon ID
or tool name. Use a plain SVG root and the classes in curated/wireshark.svg.
Use face, shade, light, hole, line and ink for geometry, and one short cyan
and pink path each. Both looks use this same geometry. Map additional names
in aliases.json. A sec-tool.svg override takes priority for the security drawer.
Reinstall to copy new artwork or use `./graphite-icons build --out /tmp/graphite-preview`
to preview without activation. Use --palette with a colors.toml for another theme.

The system catalog and glyph library come from Umbra under LICENSE.umbra.
App logos are processed locally and embedded as PNG in SVG. The freedesktop
theme inherits Adwaita symbolic artwork. Absolute Icon paths bypass theme lookup.
