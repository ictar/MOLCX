# SEA documentation — repo copy

These are the versioned copies of the Southeast Asia dataset docs. The working set
lives beside the data at `downloads/SEA/`, which is a **symlink to the work
filesystem** — git sees the symlink as a single entry and cannot track, ignore or
diff anything beneath it. That is why the docs are duplicated here.

| | |
|---|---|
| `MOLCA_SEA_datasets.md` | Tables 1–4: dataset provenance, temporal availability, download status, and every map-generation run with its findings |
| `README.md` | Index, plus the two shared auth mechanisms (GEE OAuth, `downloadResource` link minting) |
| `<Dataset>/README.md` | Per-dataset: what it is, how to download it, and the gotchas that would otherwise cost repeated failed attempts |

**Keeping the two in sync.** After editing either side:

```sh
rsync -a --include='*/' --include='*.md' --exclude='*' downloads/SEA/ docs/sea/
```

Data, link CSVs, legends and credentials deliberately stay on the work filesystem —
only the markdown is versioned.

**No credentials here.** Secrets live in `~/.config/molcx/env` (mode 600); see
`.env.example` at the repo root for the variable names.
