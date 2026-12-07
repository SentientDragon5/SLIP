# Icon Example

SLIP's own icon, made in SLIP.

- **Icon** (Output Vector) draws the figure from Rect and Shape layers (the body and arms are one SDF Group) and exports `icon.svg`.
- **Icon ICO** (Output Texture, in the Windows Icon folder) draws Icon through a Render Texture layer and exports `icon.ico`, holding the sizes 16 to 256 px.

`icon.ico` is the app's icon: the window uses it at runtime and `slip.spec` builds it into `slip.exe`.

## Rerender without opening the window

`--export` loads a project, exports every output that has exports on, and exits without showing a window.

With the exe (from the folder holding `slip.exe`):

```powershell
Start-Process .\slip.exe -ArgumentList '--export', 'examples\icon\project.slip' -Wait -NoNewWindow
```

`slip.exe` is a windowed app, so PowerShell does not wait for it on its own: `-Wait` makes it wait. It prints nothing; check the dates on `icon.svg` and `icon.ico`.

From source (from the repository root), which prints each file it writes:

```powershell
python main.py --export examples/icon/project.slip
```
