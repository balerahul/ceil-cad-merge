# Ceiling Generator

A Python tool that merges ceiling tiles and features into a single STL file from CSV placement data and an STL parts database.

## Features

- **CSV-driven placement**: Define feature locations using simple CSV format
- **Flexible STL database**: Support for multiple naming conventions and directory structures
- **Robust validation**: Comprehensive input validation with detailed error reporting
- **Memory efficient**: Chunked processing for large meshes
- **Comprehensive reporting**: Generates manifest, validation reports, and build summaries

## Installation

1. Clone or download this project
2. Install dependencies:

```bash
pip install -r requirements.txt
```

## Quick Start

1. **Create a configuration file**:
```bash
python main.py --create-config config.yaml
```

2. **Edit the configuration** to point to your files and directories:
```yaml
input:
  csv_file: "./placements.csv"          # Your CSV placement file
  ceiling_dir: "./stl_files/ceiling/"
  acinlet_dir: "./stl_files/ac_inlets/"
  # ... edit other paths
```

3. **Prepare your CSV file** with columns: `name,type,x,y`
```csv
name,type,x,y
acinlet_x2_y3,acinlet,2,3
acoutlet_x5_y7,acoutlet,5,7
```

4. **Run the generator**:
```bash
# Use CSV file specified in config
python main.py --config config.yaml

# Or override CSV file from command line
python main.py placements.csv --config config.yaml
```

## Usage

### Basic Usage
```bash
# Generate using CSV file from config
python main.py --config config.yaml

# Override CSV file from command line
python main.py placements.csv --config config.yaml

# Use custom config and output directory
python main.py placements.csv --config my_config.yaml --output ./build/

# Validate inputs only (no generation)
python main.py --config config.yaml --validate-only

# Verbose output for debugging
python main.py --config config.yaml --verbose
```

### Configuration

The tool uses YAML configuration files. See `config.example.yaml` for all available options:

- **Input directories**: Paths to STL file collections
- **File naming templates**: Flexible naming patterns for STL files
- **Merge settings**: Control how meshes are combined
- **Behavior settings**: Error handling and collision policies
- **Output settings**: Control output structure and naming

### CSV Format

Input CSV must have these columns:
- `name`: Feature identifier (e.g., "acinlet_x2_y3")
- `type`: Feature type (acinlet, acoutlet, vinlet, voutlet)
- `x`: Grid X coordinate (1-based)
- `y`: Grid Y coordinate (1-based)

### STL File Structure

The tool expects this STL file organization:

```
stl_files/
├── ceiling/
│   ├── ceil_x1_y1.stl    # Base ceiling tiles
│   ├── ceil_x1_y2.stl
│   └── ...
├── ac_inlets/
│   ├── acinlet_ring_x2_y3.stl    # Ring parts (merged into ceiling)
│   ├── acinlet_x2_y3.stl         # Inner parts (copied to output)
│   └── ...
└── ...
```

## Output Structure

Generated outputs include:

```
build/20240917_143022_placements/
├── ceiling_merged.stl       # Main merged STL file
├── parts/                   # Individual feature parts
│   ├── acinlet_x2_y3.stl
│   └── ...
├── manifest.json            # Machine-readable build data
├── validation_report.txt    # Human-readable validation summary
└── build_summary.txt        # Human-readable build summary
```

## Advanced Features

### Collision Handling
Configure how overlapping features are handled:
- `error`: Stop processing (default)
- `warn`: Log warning and continue
- `keep-first`: Use first feature, ignore others

### Memory Management
- Automatic chunked writing for large meshes
- Configurable mesh caching
- Optional normal recomputation

### Validation
Comprehensive validation includes:
- File existence checks
- CSV format validation
- Configuration validation
- Feature collision detection
- Grid consistency checks

## Project Structure

```
ceil-cad-merge/
├── src/                     # Source code
│   ├── config.py           # Configuration management
│   ├── csv_parser.py       # CSV processing
│   ├── stl_loader.py       # STL file loading
│   ├── mesh_merger.py      # Mesh merging logic
│   ├── validator.py        # Input validation
│   └── generator.py        # Main orchestrator
├── tests/                   # Test files
├── main.py                 # CLI entry point
├── requirements.txt        # Dependencies
├── config.example.yaml     # Example configuration
└── README.md              # This file
```

## Troubleshooting

### Common Issues

1. **Missing STL files**: Check that all required files exist in configured directories
2. **Invalid CSV format**: Ensure CSV has required columns with correct data types
3. **Memory issues**: Enable `chunk_write` in configuration for large meshes
4. **Coordinate mismatches**: Verify 1-based indexing in CSV coordinates

### Getting Help

Run with `--verbose` flag for detailed logging:
```bash
python main.py placements.csv --verbose
```

Use `--validate-only` to check inputs without generating output:
```bash
python main.py placements.csv --validate-only
```

## License

This project is provided as-is for ceiling generation workflows.