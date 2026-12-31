# Operations

Run Python 3.12 from the skill folder, or use the absolute path to `scripts/simready.py`. CLI output is JSON. No editor or service account is needed.

```powershell
$cli = "scripts/simready.py"
python -B $cli datasets
python -B $cli search "cardboard box" --category Warehouse --limit 2
python -B $cli search "blue plastic box" --semantic --limit 2
python -B $cli search "pallet wood" --limit 5 --no-cache
python -B $cli show $pin
python -B $cli fetch $pin --max-mib 32
python -B $cli verify $pin
```

Copy the selected result's entire `pin` (namespace/dataset/asset@commit) into `$pin`. No automatic first-result selection. Use `--dataset namespace/name` with search. The official index and category tree are cached for one hour. Use search's `--refresh` to recheck the snapshot. Semantic results must match the same index version of the asset. A missing category tree, limited search window or a metadata failure is not evidence of absence. Research mode (`search --research`) permits inspecting other licenses only.

Always report each candidate's `estimated_transfer_bytes` (optionally also `estimated_transfer_mib`) even for a brief recommendation. This counts only the model package content needed for a fetch. It excludes previews, duplicate SHA-256 content, verified same-pin cache hits, metadata, headers and retries. `transfer_basis=empty_cache` means the first download estimate from a metadata-only `--no-cache` query. `unique_bytes` is the cold size. `payload_bytes` counts all restored paths for disk budgeting. After fetch use `payload_received` for measured successful payload bytes.

Cache defaults to LocalAppData/SimReadyAdvisor on Windows. Pass an absolute `--cache` before the verb or set `SIMREADY_CACHE`. Use a trusted local disk outside repositories. Verify is offline. Fetch rechecks SHA-256 and repairs missing payload files. On metadata mismatch stop and investigate using a clean cache. The receipt and license are under meta, the verified roots under assets. Keep both. Package BOM coverage does not prove complete USD composition.

For authorized Windows 5.9 tests on a trusted, locally reviewed package, run `python scripts/ue_lab.py $pin --editor $absoluteEditorCmdPath` in the same cache environment. It uses a fresh content-only project under the cache, PythonScriptPlugin and USDImporter in that project only. Review source.json, result.json and saved assets. No editor session or live level is targeted. Failure to resolve references or missing import evidence requires investigation. Do not run external resolvers, code or installers supplied by assets.

## Running editor

Search normally from outside UE. A request for suggestions alone needs no editor access. For authorized import or placement, use the exact Windows UE 5.9 project, an enabled Python Editor Script Plugin, Editor Scripting Utilities, and USDImporter or USDCore enabled in the descriptor. Leave settings untouched. Target a trusted local project and supported single-root static prop.

1. Set `$uproject` to the absolute project file and `$level` to the intended map package (e.g. `/Game/Maps/Warehouse`). Use the same cache throughout. Run `python -B scripts/ue_live.py status --project $uproject`. If already attached, compare the path, PID, engine and level with the intended editor.
2. If unattached, run `python -B scripts/ue_live.py connect --project $uproject`. This **prints** one local command. In an already identified and authorized editor session, dispatch that exact `editor_console` value once through an available console execution tool, after checking its schema and safety requirements. Otherwise use Output Log in Cmd mode. Do not execute downloaded scripts, paste model metadata as code, open network listeners or register global services. A command acknowledgment is insufficient. Recheck status and stop if the project, level, PID or version is wrong, the registry is loading or play is active.
3. Use the engine's matching `UnrealEditor-Cmd.exe` path from status. Use the exact approved pin from search. If the package is missing, fetch only when authorized. Run the following steps only as far as requested. Replace the example placement values with the intended pivot position, yaw in degrees and uniform scale.

```powershell
$manage = "scripts/ue_import.py"
$live = "scripts/ue_live.py"
python -B scripts/simready.py verify $pin
python -B $manage plan $pin --project $uproject
python -B $live import $pin --project $uproject --level $level --editor $editor
python -B $manage resolve ($pin.Split('@')[0]) --project $uproject
python -B $live place $pin --project $uproject --level $level --id ShelfBox01 --at 125 -75 40 --yaw 35 --scale 1.25
python -B $live inspect --project $uproject --level $level --id ShelfBox01
```

Use `--cache` on import and plan for custom caches. Use `--mesh-index` (zero-based) if the pin has multiple meshes. For an explicit version switch use `$live select $pin --project $uproject --level $level` with Python. Re-resolve after switching. Existing actors retain their original meshes. IDs are unique among loaded actors. Do not assume uniqueness across unloaded World Partition cells or hidden sublevels. Use a fully loaded persistent map for placement.

4. A fresh import stages and audits in separate processes. The active editor commits new packages and checks its Asset Registry and bindings. If registration fails after publication, inspect list/status and rerun the same pin to register it. On timeout, check status, list and the original actor ID before retrying. Never change an ID to mask a conflict. Undo reverses one placement, leaving managed packages intact. Saving the user's map is separate and requires explicit authorization.
5. Run `python -B scripts/ue_live.py disconnect --project $uproject` when finished with a connection you opened. It stops only the local callback. Keep the user's editor open.

## Managed UE 5.9 import

Use these commands from the skill folder with the user's exact closed Windows UE 5.9 project, a verified cached pin and the installed UnrealEditor-Cmd.exe. Keep the same cache and pass its absolute path with `--cache` if necessary. The project must already have USDImporter or USDCore explicitly enabled. Never edit project configuration as a side effect.

```powershell
$manage = "scripts/ue_import.py"
python -B $manage plan $pin --project $uproject
python -B $manage import $pin --project $uproject --editor $editor
python -B $manage list --project $uproject
python -B $manage select $pin --project $uproject
python -B $manage resolve ($pin.Split('@')[0]) --project $uproject
python -B $manage audit --project $uproject --editor $editor
```

Use plan before writing. Category comes from the asset name, cached index and fallback rules. A requested `--category Warehouse` override can be passed to plan and import for a new pin. Import adds missing managed packages only, selects new versions and leaves already installed pins unchanged. Use select only for a requested switch. Resolve returns the current mesh paths for a logical name. Never assume selecting a version rewrites placed actors.

Keep `SimReady/manifest.json` beside the project's Content folder under source control together with the generated `Content/SimReady` packages. The registry records provenance, immutable versions, SHA-256 and material bindings. Shared objects are immutable. Duplicate into a separate authoring folder for edits. An audit uses a separate UE process to load a clean copy of the managed graph. It cannot verify the target's rendering configuration, runtime physics or packaging. Use the standalone probe for detailed source measurements. No batch migration, deletion or modification of existing user assets is authorized.

Sources: [index](https://github.com/NVIDIA-Omniverse/simready-central), [library](https://docs.omniverse.nvidia.com/simready/latest/simready-central.html), [UE USD](https://dev.epicgames.com/documentation/unreal-engine/universal-scene-description-in-unreal-engine?application_version=5.9).
