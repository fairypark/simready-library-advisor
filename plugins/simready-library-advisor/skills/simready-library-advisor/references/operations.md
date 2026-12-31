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

Sources: [index](https://github.com/NVIDIA-Omniverse/simready-central), [library](https://docs.omniverse.nvidia.com/simready/latest/simready-central.html), [UE USD](https://dev.epicgames.com/documentation/unreal-engine/universal-scene-description-in-unreal-engine?application_version=5.9).
