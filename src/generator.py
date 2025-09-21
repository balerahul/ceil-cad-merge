"""Main orchestrator for ceiling generator."""

import os
import json
import shutil
import logging
from datetime import datetime
from typing import Dict, Any, List

from .config import Config, ConfigError
from .csv_parser import CSVParser, CSVParseError
from .stl_loader import STLLoader, STLLoadError
from .mesh_merger import MeshMerger, MeshMergeError
from .validator import Validator, ValidationError


class GeneratorError(Exception):
    """Generator execution error."""
    pass


class CeilingGenerator:
    """Main orchestrator for ceiling generation pipeline."""

    def __init__(self, config_path: str):
        """Initialize ceiling generator.

        Args:
            config_path: Path to configuration file

        Raises:
            GeneratorError: If initialization fails
        """
        try:
            self.config = Config(config_path)
            self.logger = self._setup_logging()
            self.stl_loader = STLLoader(self.config)
            self.mesh_merger = MeshMerger(self.config)
            self.validator = Validator(self.config)

            self.logger.info("Ceiling generator initialized successfully")

        except (ConfigError, Exception) as e:
            raise GeneratorError(f"Failed to initialize generator: {e}")

    def _setup_logging(self) -> logging.Logger:
        """Setup logging configuration."""
        level = getattr(logging, self.config.logging_config['level'].upper())
        logging.basicConfig(
            level=level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        return logging.getLogger(__name__)

    def generate(self, csv_path: str, output_dir: str = None) -> Dict[str, Any]:
        """Execute the complete ceiling generation pipeline.

        Args:
            csv_path: Path to placement CSV file
            output_dir: Optional output directory override

        Returns:
            Dictionary with generation results and metadata

        Raises:
            GeneratorError: If generation fails
        """
        start_time = datetime.now()
        csv_basename = os.path.splitext(os.path.basename(csv_path))[0]

        self.logger.info(f"Starting ceiling generation for: {csv_path}")

        try:
            # Step 1: Parse CSV
            self.logger.info("Step 1: Parsing CSV file")
            csv_parser = self._parse_csv(csv_path)

            # Step 2: Validate inputs
            self.logger.info("Step 2: Validating inputs")
            self._validate_inputs(csv_parser)

            # Step 3: Determine output directory
            if output_dir is None:
                output_dir = self.config.resolve_output_dir(csv_basename)
            self.logger.info(f"Output directory: {output_dir}")

            # Step 4: Load STL files
            self.logger.info("Step 3: Loading STL files")
            ceiling_tiles, feature_rings = self._load_stl_files(csv_parser)

            # Step 5: Merge meshes
            self.logger.info("Step 4: Merging meshes")
            merged_mesh = self._merge_meshes(ceiling_tiles, feature_rings)

            # Step 6: Save output
            self.logger.info("Step 5: Saving output")
            output_files = self._save_output(
                merged_mesh, output_dir, csv_parser, ceiling_tiles, feature_rings
            )

            # Step 7: Generate reports
            self.logger.info("Step 6: Generating reports")
            reports = self._generate_reports(
                csv_parser, ceiling_tiles, feature_rings, merged_mesh, output_dir
            )

            # Calculate execution time
            end_time = datetime.now()
            execution_time = (end_time - start_time).total_seconds()

            # Compile final results
            results = {
                'success': True,
                'execution_time_seconds': execution_time,
                'input': {
                    'csv_path': csv_path,
                    'csv_basename': csv_basename
                },
                'output': {
                    'directory': output_dir,
                    'files': output_files
                },
                'statistics': {
                    'ceiling_tiles_loaded': len(ceiling_tiles),
                    'feature_rings_loaded': len(feature_rings),
                    'total_features': csv_parser.feature_count,
                    'unique_cells': csv_parser.unique_cells_count,
                    'grid_dimensions': csv_parser.get_grid_dimensions()
                },
                'reports': reports
            }

            self.logger.info(f"Generation completed successfully in {execution_time:.2f}s")
            return results

        except Exception as e:
            self.logger.error(f"Generation failed: {e}")
            raise GeneratorError(f"Ceiling generation failed: {e}")

    def _parse_csv(self, csv_path: str) -> CSVParser:
        """Parse CSV file with error handling."""
        try:
            return CSVParser(csv_path)
        except CSVParseError as e:
            raise GeneratorError(f"CSV parsing failed: {e}")

    def _validate_inputs(self, csv_parser: CSVParser):
        """Validate all inputs with error handling."""
        validation_passed = self.validator.validate_all(csv_parser)

        if not validation_passed:
            error_count = sum(1 for issue in self.validator.issues if issue.severity == 'error')
            raise GeneratorError(
                f"Validation failed with {error_count} errors. "
                f"Run with verbose logging to see details."
            )

        # Log warnings
        warning_count = sum(1 for issue in self.validator.issues if issue.severity == 'warning')
        if warning_count > 0:
            self.logger.warning(f"Validation passed with {warning_count} warnings")

    def _load_stl_files(self, csv_parser: CSVParser):
        """Load all required STL files."""
        try:
            # Load ceiling tiles
            max_x, max_y = csv_parser.get_grid_dimensions()
            ceiling_tiles = self.stl_loader.load_all_ceiling_tiles(max_x, max_y)

            # Load feature rings
            feature_rings, failed_rings = self.stl_loader.load_feature_stls(csv_parser.placements)

            if failed_rings and self.config.behavior['fail_on_missing_files']:
                failed_count = len(failed_rings)
                raise GeneratorError(f"Failed to load {failed_count} required ring STLs")

            return ceiling_tiles, feature_rings

        except STLLoadError as e:
            raise GeneratorError(f"STL loading failed: {e}")

    def _merge_meshes(self, ceiling_tiles, feature_rings):
        """Merge all meshes into final result."""
        try:
            merged_mesh = self.mesh_merger.merge_meshes(ceiling_tiles, feature_rings)

            # Validate merged mesh
            validation_result = self.mesh_merger.validate_merged_mesh(merged_mesh)
            if not validation_result['is_valid']:
                errors = validation_result['errors']
                raise GeneratorError(f"Merged mesh validation failed: {errors}")

            # Log warnings
            if validation_result['warnings']:
                for warning in validation_result['warnings']:
                    self.logger.warning(f"Merged mesh: {warning}")

            return merged_mesh

        except MeshMergeError as e:
            raise GeneratorError(f"Mesh merging failed: {e}")

    def _save_output(self, merged_mesh, output_dir, csv_parser, ceiling_tiles, feature_rings):
        """Save all output files."""
        try:
            # Create output directory
            os.makedirs(output_dir, exist_ok=True)

            output_files = {}

            # Save merged ceiling STL
            ceiling_filename = self.config.output_settings['ceiling_filename']
            ceiling_path = os.path.join(output_dir, ceiling_filename)
            save_stats = self.mesh_merger.save_merged_mesh(merged_mesh, ceiling_path)
            output_files['ceiling_stl'] = save_stats

            # Copy inner part STLs
            parts_dirname = self.config.output_settings['parts_dirname']
            parts_dir = os.path.join(output_dir, parts_dirname)
            os.makedirs(parts_dir, exist_ok=True)

            inner_paths = self.stl_loader.get_inner_stl_paths(csv_parser.placements)
            copied_parts = []

            for source_path, dest_filename in inner_paths:
                dest_path = os.path.join(parts_dir, dest_filename)
                shutil.copy2(source_path, dest_path)
                copied_parts.append({
                    'source': source_path,
                    'destination': dest_path,
                    'filename': dest_filename
                })

            output_files['parts'] = {
                'directory': parts_dir,
                'copied_files': copied_parts,
                'count': len(copied_parts)
            }

            return output_files

        except Exception as e:
            raise GeneratorError(f"Failed to save output: {e}")

    def _generate_reports(self, csv_parser, ceiling_tiles, feature_rings, merged_mesh, output_dir):
        """Generate manifest and validation reports."""
        try:
            reports = {}

            # Generate manifest.json
            manifest = self._create_manifest(
                csv_parser, ceiling_tiles, feature_rings, merged_mesh
            )
            manifest_path = os.path.join(output_dir, 'manifest.json')
            with open(manifest_path, 'w') as f:
                json.dump(manifest, f, indent=2, default=str)
            reports['manifest'] = manifest_path

            # Generate validation report
            validation_report = self.validator.get_validation_report()
            validation_path = os.path.join(output_dir, 'validation_report.txt')
            with open(validation_path, 'w') as f:
                self._write_validation_report(f, validation_report)
            reports['validation'] = validation_path

            # Generate build summary
            summary_path = os.path.join(output_dir, 'build_summary.txt')
            with open(summary_path, 'w') as f:
                self._write_build_summary(
                    f, csv_parser, ceiling_tiles, feature_rings, merged_mesh
                )
            reports['summary'] = summary_path

            return reports

        except Exception as e:
            raise GeneratorError(f"Failed to generate reports: {e}")

    def _create_manifest(self, csv_parser, ceiling_tiles, feature_rings, merged_mesh):
        """Create machine-readable manifest."""
        merge_summary = self.mesh_merger.get_merge_summary(
            ceiling_tiles, feature_rings, merged_mesh
        )

        return {
            'generator': {
                'version': '1.0.0',
                'timestamp': datetime.now().isoformat(),
                'config_settings': {
                    'merge_method': self.config.merge_settings['method'],
                    'recompute_normals': self.config.merge_settings['recompute_normals'],
                    'collision_policy': self.config.behavior['collision_policy']
                }
            },
            'input': {
                'grid_dimensions': csv_parser.get_grid_dimensions(),
                'total_features': csv_parser.feature_count,
                'feature_types': csv_parser.get_feature_types_summary(),
                'unique_cells': csv_parser.unique_cells_count
            },
            'processing': merge_summary,
            'output': {
                'triangle_count': len(merged_mesh.vectors),
                'bounds': {
                    'min': merged_mesh.min_.tolist(),
                    'max': merged_mesh.max_.tolist()
                }
            },
            'validation': self.validator.get_validation_report()
        }

    def _write_validation_report(self, file, validation_report):
        """Write human-readable validation report."""
        summary = validation_report['summary']

        file.write("CEILING GENERATOR - VALIDATION REPORT\n")
        file.write("=" * 50 + "\n\n")

        file.write(f"Validation Status: {'PASSED' if summary['validation_passed'] else 'FAILED'}\n")
        file.write(f"Total Issues: {summary['total_issues']}\n")
        file.write(f"Errors: {summary['errors']}\n")
        file.write(f"Warnings: {summary['warnings']}\n")
        file.write(f"Info Messages: {summary['infos']}\n\n")

        if summary['errors'] > 0:
            file.write("ERRORS:\n")
            file.write("-" * 20 + "\n")
            for error in validation_report['issues_by_severity']['errors']:
                file.write(f"• {error}\n")
            file.write("\n")

        if summary['warnings'] > 0:
            file.write("WARNINGS:\n")
            file.write("-" * 20 + "\n")
            for warning in validation_report['issues_by_severity']['warnings']:
                file.write(f"• {warning}\n")
            file.write("\n")

        if summary['infos'] > 0:
            file.write("INFORMATION:\n")
            file.write("-" * 20 + "\n")
            for info in validation_report['issues_by_severity']['infos']:
                file.write(f"• {info}\n")
            file.write("\n")

    def _write_build_summary(self, file, csv_parser, ceiling_tiles, feature_rings, merged_mesh):
        """Write human-readable build summary."""
        max_x, max_y = csv_parser.get_grid_dimensions()

        file.write("CEILING GENERATOR - BUILD SUMMARY\n")
        file.write("=" * 50 + "\n\n")

        file.write("INPUT:\n")
        file.write(f"• Grid Dimensions: {max_x} x {max_y} ({max_x * max_y} total cells)\n")
        file.write(f"• Total Features: {csv_parser.feature_count}\n")
        file.write(f"• Occupied Cells: {csv_parser.unique_cells_count}\n")
        file.write(f"• Feature Types: {csv_parser.get_feature_types_summary()}\n\n")

        file.write("PROCESSING:\n")
        file.write(f"• Ceiling Tiles Loaded: {len(ceiling_tiles)}\n")
        file.write(f"• Feature Rings Loaded: {len(feature_rings)}\n")
        file.write(f"• Merge Method: {self.config.merge_settings['method']}\n\n")

        file.write("OUTPUT:\n")
        file.write(f"• Final Triangle Count: {len(merged_mesh.vectors)}\n")
        file.write(f"• Mesh Bounds: {merged_mesh.min_.tolist()} to {merged_mesh.max_.tolist()}\n")

        # Calculate mesh statistics
        mesh_info = self.stl_loader.get_mesh_info(merged_mesh)
        file.write(f"• Surface Area: {mesh_info['surface_area']:.2f}\n")
        if mesh_info['volume'] > 0:
            file.write(f"• Volume: {mesh_info['volume']:.2f}\n")

        file.write(f"\nGenerated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")