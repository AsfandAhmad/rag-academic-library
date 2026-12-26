# 3D models

The app looks for three files here. If one is missing or unreadable it shows a 3D placeholder built from code, labelled "Placeholder 3D model". The label goes away once the files are in place (the dragon scene needs both `dragon.glb` and `lamp.glb`). No code change is needed: add the file and reload.

| File | Shown as | Scaled to (units) | Animation clips |
|---|---|---|---|
| `ustad.glb` | Ustad Kamil | 4.15 high | `idle`, `listening`, `thinking`, `speaking` |
| `dragon.glb` | Dragon rising from the lamp | 4.6 high | `rise` (played once, 3.6 s or less), `idle` |
| `lamp.glb` | Brass lamp | 1.5 high | none, or `idle` |

- **Format:** glTF 2.0 binary (`.glb`), textures embedded. Draco, Meshopt and KTX2 compression are not supported.
- **Clips:** matched by name, ignoring case; `Armature|Idle` also works. Looping clips should start and end on the same pose. If a clip is missing, `idle` plays instead and the app adds a small body movement for that state.
- **Orientation:** +Y up, facing +Z.
- **Scale and position:** any. The app resizes each model to the height above, centres it and stands it on the ground, using its rest pose.
- **Lamp:** put the spout on the +X side, with its opening about 1.36 right of centre and 0.98 up after scaling. The smoke starts there.
- **Budget per file:** about 3 MB, 40,000 triangles, 60 bones, two materials and 1024 px textures.
- **Look:** Ustad Kamil is an elderly librarian with a turban, white beard, round glasses, cream robe and brown waistcoat. The dragon is a golden Chinese dragon.

## Licence

Only add models you made, commissioned or have a licence for that covers use in this app and sharing this repository. Record the author, source and licence of each file in this folder. Do not export models from games or films, or trace them from the design PDF.
