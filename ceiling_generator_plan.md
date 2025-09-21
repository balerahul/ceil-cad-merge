# Ceiling Generator (CSV → STL) — Project Plan
*A concrete, implementation-ready plan for an AI model to code a Python project that builds a merged ceiling STL from a placement CSV and an STL parts database.*

---

##  Goals & Requirements

**Inputs**
1. **Placement CSV** (validated from your sample):
   - Columns: `name,type,x,y`
   - `type ∈ {acinlet, acoutlet, vinlet, voutlet}`
   - `name` mirrors type and indices, e.g., `acinlet_x2_y3`
2. **STL database** (per grid cell `x,y`):
   - Base ceiling tile: `ceil_x{X}_y{Y}.stl` *(or `ciel_x{X}_y{Y}.stl`; handle both via config)*
   - For each placed feature type:
     - **Outer ring** (becomes part of ceiling): `{type}_ring_x{X}_y{Y}.stl`  
       (e.g., `acinlet_ring_x2_y3.stl`)
     - **Inner piece** (standalone inlet/outlet body): `{type}_x{X}_y{Y}.stl`  
       (e.g., `acinlet_x2_y3.stl`)

**Outputs**
- **One merged STL** containing:
  - All **base ceiling tiles** for the full `nx × ny` grid
  - **All ring STLs** at cells where features are present
- **Output package directory** containing:
  - `ceiling_merged.stl`
  - `parts/` with **all referenced inner** inlet/outlet STLs (copied as-is)
  - `manifest.json` (machine-readable build report)
  - `validation_report.txt` (human-readable summary)

**Assumptions / Constraints**
- Indices are **1-based** (`x ≥ 1`, `y ≥ 1`).
- STLs are **pre-positioned** in global coordinates (no transforms needed); fallback transform is configurable if required.
- Multiple features may exist at a single cell (e.g., `acinlet` + `voutlet`); all corresponding rings are included.


##  Configuration (YAML)

**`config.example.yaml`**
```yaml
# Grid (optional; infer from CSV max x/y if omitted)
grid:
  nx: 12
  ny: 8
  index_base: 1

# File naming templates
templates:
  ceiling: "{prefix}_x{x}_y{y}.stl"
  ring:    "{type}_ring_x{x}_y{y}.stl"
  inner:   "{type}_x{x}_y{y}.stl"

# Prefixes & synonyms
naming:
  ceiling_prefixes: ["ceil", "ciel"]   # try in order
  type_map:
    acinlet:   { sys: "ac",   io: "inlet"  }
    acoutlet:  { sys: "ac",   io: "outlet" }
    vinlet:    { sys: "v", io: "inlet"  }
    voutlet:   { sys: "v", io: "outlet" }


input:
  ceiling_dir: "./ciel_dir/"  
  acinlet_dir:  "./relevant_dir/"
  acoutlet_dir: "./relevant_dir/"
  vinlet_dir:   "./relevant_dir/"
  voutlet_dir:  "./relevant_dir/"

# Merge settings
merge:
  method: "concat"        # fast facet concatenation; assumes pre-fit geometry
  recompute_normals: false
  chunk_write: true       # stream to limit memory

# Output
output:
  dir: "build/{stamp}_{label}"   # label defaults to CSV basename
  ceiling_filename: "ceiling_merged.stl"
  parts_dirname: "parts"

# Behavior
behavior:
  assume_prepositioned: true     # if false, require cell_size & origin
  collision_policy: "error"      # "error" | "warn" | "keep-first"
  allow_multi_feature_per_cell: true
  fail_on_missing_files: true

# Logging
logging:
  level: "INFO"
```

