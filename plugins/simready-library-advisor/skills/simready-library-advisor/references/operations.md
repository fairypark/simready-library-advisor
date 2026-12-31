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
