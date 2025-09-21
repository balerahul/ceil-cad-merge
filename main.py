#!/usr/bin/env python3
"""
Ceiling Generator CLI - Convert CSV placement data to merged ceiling STL

Usage:
    python main.py <csv_file> [options]

Example:
    python main.py placements.csv --config config.yaml --output build/
"""

import argparse
import os
import sys
import logging
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.generator import CeilingGenerator, GeneratorError
from src.config import ConfigError
from src.validator import Validator


def setup_cli_logging(verbose: bool = False):
    """Setup CLI logging configuration."""
    level = logging.DEBUG if verbose else logging.INFO
    formatter = logging.Formatter(
        '%(levelname)s: %(message)s' if not verbose else
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.addHandler(handler)

    return root_logger


def validate_inputs(csv_file: str, config_file: str) -> None:
    """Validate CLI inputs before processing."""
    if not os.path.exists(csv_file):
        raise ValueError(f"CSV file not found: {csv_file}")

    if not csv_file.lower().endswith('.csv'):
        raise ValueError(f"Input file must be a CSV file: {csv_file}")

    if not os.path.exists(config_file):
        raise ValueError(f"Configuration file not found: {config_file}")

    if not config_file.lower().endswith(('.yaml', '.yml')):
        raise ValueError(f"Configuration file must be YAML: {config_file}")


def create_default_config(config_path: str) -> None:
    """Create a default configuration file."""
    default_config = """# Ceiling Generator Configuration
# Grid (optional; infer from CSV max x/y if omitted)
grid:
  nx: null  # Will be inferred from CSV
  ny: null  # Will be inferred from CSV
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

# Input files and directories - MODIFY THESE PATHS
input:
  csv_file: "./placements.csv"  # CSV file with feature placements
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
"""

    with open(config_path, 'w') as f:
        f.write(default_config)

    print(f"Created default configuration file: {config_path}")
    print("Please edit the input directory paths before running the generator.")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Generate merged ceiling STL from CSV placement data",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage with CSV file specified in config
  python main.py --config config.yaml

  # Override CSV file from command line
  python main.py placements.csv --config config.yaml

  # With custom config and output directory
  python main.py placements.csv --config my_config.yaml --output ./build/

  # Create default configuration file
  python main.py --create-config config.yaml

  # Verbose output for debugging
  python main.py --config config.yaml --verbose

  # Validate only (don't generate)
  python main.py --config config.yaml --validate-only
        """
    )

    # Main arguments
    parser.add_argument(
        'csv_file',
        nargs='?',
        help='CSV file with feature placements (columns: name, type, x, y). If not provided, uses csv_file from config.'
    )

    # Configuration options
    parser.add_argument(
        '--config', '-c',
        default='config.yaml',
        help='Configuration YAML file (default: config.yaml)'
    )

    parser.add_argument(
        '--output', '-o',
        help='Output directory (overrides config setting)'
    )

    # Utility options
    parser.add_argument(
        '--create-config',
        metavar='CONFIG_FILE',
        help='Create a default configuration file and exit'
    )

    parser.add_argument(
        '--validate-only',
        action='store_true',
        help='Only validate inputs, do not generate output'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )

    # Parse arguments
    args = parser.parse_args()

    # Setup logging
    logger = setup_cli_logging(args.verbose)

    try:
        # Handle config creation
        if args.create_config:
            create_default_config(args.create_config)
            return 0

        # Initialize generator first to access config
        logger.info(f"Initializing ceiling generator with config: {args.config}")
        generator = CeilingGenerator(args.config)

        # Resolve CSV file (from CLI or config)
        csv_file = args.csv_file or generator.config.csv_file
        if not csv_file:
            parser.error("CSV file must be provided via command line or config file (or use --create-config)")

        # Validate inputs
        validate_inputs(csv_file, args.config)

        # Validation-only mode
        if args.validate_only:
            logger.info("Running validation only...")
            from src.csv_parser import CSVParser

            csv_parser = CSVParser(csv_file)
            validation_passed = generator.validator.validate_all(csv_parser)

            # Print validation summary
            generator.validator.print_validation_summary()

            if validation_passed:
                logger.info("✓ Validation passed - ready for generation")
                return 0
            else:
                logger.error("✗ Validation failed - fix errors before generation")
                return 1

        # Run generation
        logger.info(f"Processing CSV file: {csv_file}")
        results = generator.generate(csv_file, args.output)

        # Print success summary
        stats = results['statistics']
        output_dir = results['output']['directory']

        print(f"\n{'='*60}")
        print("CEILING GENERATION COMPLETED SUCCESSFULLY")
        print(f"{'='*60}")
        print(f"Input CSV: {csv_file}")
        print(f"Grid Size: {stats['grid_dimensions'][0]} x {stats['grid_dimensions'][1]}")
        print(f"Features Processed: {stats['total_features']}")
        print(f"Ceiling Tiles: {stats['ceiling_tiles_loaded']}")
        print(f"Feature Rings: {stats['feature_rings_loaded']}")
        print(f"Execution Time: {results['execution_time_seconds']:.2f} seconds")
        print(f"\nOutput Directory: {output_dir}")
        print(f"Main STL File: {results['output']['files']['ceiling_stl']['output_path']}")
        print(f"Parts Directory: {results['output']['files']['parts']['directory']}")
        print(f"Parts Copied: {results['output']['files']['parts']['count']}")
        print(f"\nReports Generated:")
        for report_type, report_path in results['reports'].items():
            print(f"  • {report_type}: {report_path}")

        return 0

    except (ValueError, ConfigError, GeneratorError) as e:
        logger.error(f"Error: {e}")
        return 1

    except KeyboardInterrupt:
        logger.info("Operation cancelled by user")
        return 1

    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())