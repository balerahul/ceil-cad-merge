"""Input validation and error checking for ceiling generator."""

import os
import logging
from typing import List, Dict, Any, Set, Tuple
from dataclasses import dataclass

from .config import Config, ConfigError
from .csv_parser import CSVParser, FeaturePlacement, CSVParseError


class ValidationError(Exception):
    """Validation error."""
    pass


@dataclass
class ValidationIssue:
    """Represents a validation issue."""
    severity: str  # 'error', 'warning', 'info'
    category: str  # 'config', 'csv', 'files', 'collision'
    message: str
    details: Dict[str, Any] = None

    def __str__(self) -> str:
        """String representation of validation issue."""
        base = f"[{self.severity.upper()}] {self.category}: {self.message}"
        if self.details:
            base += f" (Details: {self.details})"
        return base


class Validator:
    """Comprehensive validator for ceiling generator inputs."""

    def __init__(self, config: Config):
        """Initialize validator.

        Args:
            config: Configuration object
        """
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.issues: List[ValidationIssue] = []

    def validate_all(self, csv_parser: CSVParser) -> bool:
        """Run all validations.

        Args:
            csv_parser: Parsed CSV data

        Returns:
            True if validation passes (no errors), False otherwise
        """
        self.issues.clear()

        # Run all validation checks
        self._validate_config()
        self._validate_csv_data(csv_parser)
        self._validate_file_structure(csv_parser)
        self._validate_collisions(csv_parser)
        self._validate_grid_consistency(csv_parser)

        # Count errors
        error_count = sum(1 for issue in self.issues if issue.severity == 'error')
        warning_count = sum(1 for issue in self.issues if issue.severity == 'warning')

        self.logger.info(f"Validation complete: {error_count} errors, {warning_count} warnings")

        return error_count == 0

    def _validate_config(self):
        """Validate configuration settings."""
        try:
            # Check input directories exist (skip csv_file as it's not a directory)
            input_dirs = self.config.input_dirs
            for dir_key, dir_path in input_dirs.items():
                # Skip CSV file validation here - it's handled separately
                if dir_key == 'csv_file':
                    continue

                if not os.path.exists(dir_path):
                    self.issues.append(ValidationIssue(
                        severity='error',
                        category='config',
                        message=f"Input directory does not exist: {dir_key}",
                        details={'path': dir_path}
                    ))
                elif not os.path.isdir(dir_path):
                    self.issues.append(ValidationIssue(
                        severity='error',
                        category='config',
                        message=f"Input path is not a directory: {dir_key}",
                        details={'path': dir_path}
                    ))

            # Validate collision policy
            valid_policies = {'error', 'warn', 'keep-first'}
            collision_policy = self.config.behavior['collision_policy']
            if collision_policy not in valid_policies:
                self.issues.append(ValidationIssue(
                    severity='error',
                    category='config',
                    message=f"Invalid collision policy: {collision_policy}",
                    details={'valid_policies': list(valid_policies)}
                ))

            # Validate templates
            templates = self.config.templates
            required_placeholders = {
                'ceiling': {'prefix', 'x', 'y'},
                'ring': {'type', 'x', 'y'},
                'inner': {'type', 'x', 'y'}
            }

            for template_name, template_str in templates.items():
                if template_name in required_placeholders:
                    missing_placeholders = []
                    for placeholder in required_placeholders[template_name]:
                        if f'{{{placeholder}}}' not in template_str:
                            missing_placeholders.append(placeholder)

                    if missing_placeholders:
                        self.issues.append(ValidationIssue(
                            severity='error',
                            category='config',
                            message=f"Template '{template_name}' missing placeholders",
                            details={'missing': missing_placeholders, 'template': template_str}
                        ))

        except Exception as e:
            self.issues.append(ValidationIssue(
                severity='error',
                category='config',
                message=f"Configuration validation failed: {e}"
            ))

    def _validate_csv_data(self, csv_parser: CSVParser):
        """Validate CSV data consistency."""
        try:
            # Check for name consistency warnings
            name_warnings = csv_parser.validate_name_consistency()
            for warning in name_warnings:
                self.issues.append(ValidationIssue(
                    severity='warning',
                    category='csv',
                    message=warning
                ))

            # Check for reasonable grid size
            max_x, max_y = csv_parser.get_grid_dimensions()
            if max_x > 100 or max_y > 100:
                self.issues.append(ValidationIssue(
                    severity='warning',
                    category='csv',
                    message=f"Large grid detected: {max_x} x {max_y}",
                    details={'max_x': max_x, 'max_y': max_y}
                ))

            # Check for empty regions
            occupied_cells = csv_parser.get_occupied_cells()
            total_cells = max_x * max_y
            occupied_count = len(occupied_cells)
            occupancy_rate = occupied_count / total_cells

            if occupancy_rate < 0.1:
                self.issues.append(ValidationIssue(
                    severity='info',
                    category='csv',
                    message=f"Low occupancy rate: {occupancy_rate:.1%}",
                    details={
                        'occupied_cells': occupied_count,
                        'total_cells': total_cells,
                        'occupancy_rate': occupancy_rate
                    }
                ))

        except Exception as e:
            self.issues.append(ValidationIssue(
                severity='error',
                category='csv',
                message=f"CSV validation failed: {e}"
            ))

    def _validate_file_structure(self, csv_parser: CSVParser):
        """Validate that required STL files exist."""
        max_x, max_y = csv_parser.get_grid_dimensions()

        # Check ceiling tiles
        missing_ceiling_tiles = []
        for y in range(1, max_y + 1):
            for x in range(1, max_x + 1):
                ceiling_paths = self.config.get_ceiling_file_path(x, y)
                found = any(os.path.exists(path) for path in ceiling_paths)
                if not found:
                    missing_ceiling_tiles.append((x, y, ceiling_paths))

        if missing_ceiling_tiles:
            if self.config.behavior['fail_on_missing_files']:
                for x, y, paths in missing_ceiling_tiles:
                    self.issues.append(ValidationIssue(
                        severity='error',
                        category='files',
                        message=f"Ceiling tile not found at ({x}, {y})",
                        details={'tried_paths': paths}
                    ))
            else:
                self.issues.append(ValidationIssue(
                    severity='warning',
                    category='files',
                    message=f"Missing {len(missing_ceiling_tiles)} ceiling tiles",
                    details={'count': len(missing_ceiling_tiles)}
                ))

        # Check feature files
        missing_rings = []
        missing_inners = []

        for placement in csv_parser.placements:
            # Check ring files
            ring_path = self.config.get_ring_file_path(placement.type, placement.x, placement.y)
            if not os.path.exists(ring_path):
                missing_rings.append((placement, ring_path))

            # Check inner files
            inner_path = self.config.get_inner_file_path(placement.type, placement.x, placement.y)
            if not os.path.exists(inner_path):
                missing_inners.append((placement, inner_path))

        # Report missing ring files
        if missing_rings:
            severity = 'error' if self.config.behavior['fail_on_missing_files'] else 'warning'
            for placement, path in missing_rings:
                self.issues.append(ValidationIssue(
                    severity=severity,
                    category='files',
                    message=f"Ring STL not found for {placement.type} at ({placement.x}, {placement.y})",
                    details={'path': path}
                ))

        # Report missing inner files
        if missing_inners:
            severity = 'error' if self.config.behavior['fail_on_missing_files'] else 'warning'
            for placement, path in missing_inners:
                self.issues.append(ValidationIssue(
                    severity=severity,
                    category='files',
                    message=f"Inner STL not found for {placement.type} at ({placement.x}, {placement.y})",
                    details={'path': path}
                ))

    def _validate_collisions(self, csv_parser: CSVParser):
        """Validate feature collision handling."""
        cell_features = csv_parser.get_all_cells_with_features()
        collision_policy = self.config.behavior['collision_policy']
        allow_multi = self.config.behavior['allow_multi_feature_per_cell']

        collisions = []
        for (x, y), features in cell_features.items():
            if len(features) > 1:
                if not allow_multi:
                    collisions.append((x, y, features))
                else:
                    # Check for same-type collisions
                    type_counts = {}
                    for feature in features:
                        type_counts[feature.type] = type_counts.get(feature.type, 0) + 1

                    same_type_collisions = {
                        ftype: count for ftype, count in type_counts.items() if count > 1
                    }

                    if same_type_collisions:
                        collisions.append((x, y, features, same_type_collisions))

        if collisions:
            for collision in collisions:
                x, y = collision[0], collision[1]
                features = collision[2]
                feature_list = [f.type for f in features]

                if collision_policy == 'error':
                    severity = 'error'
                elif collision_policy == 'warn':
                    severity = 'warning'
                else:  # keep-first
                    severity = 'info'

                message = f"Feature collision at ({x}, {y}): {feature_list}"
                if len(collision) > 3:  # Same-type collision
                    same_types = collision[3]
                    message += f" (same types: {same_types})"

                self.issues.append(ValidationIssue(
                    severity=severity,
                    category='collision',
                    message=message,
                    details={'features': feature_list, 'policy': collision_policy}
                ))

    def _validate_grid_consistency(self, csv_parser: CSVParser):
        """Validate grid dimensions consistency."""
        # Check if configured grid matches CSV data
        config_grid = self.config.grid
        csv_max_x, csv_max_y = csv_parser.get_grid_dimensions()

        if config_grid['nx'] is not None and config_grid['nx'] != csv_max_x:
            self.issues.append(ValidationIssue(
                severity='warning',
                category='config',
                message=f"Configured nx ({config_grid['nx']}) != CSV max x ({csv_max_x})",
                details={'config_nx': config_grid['nx'], 'csv_max_x': csv_max_x}
            ))

        if config_grid['ny'] is not None and config_grid['ny'] != csv_max_y:
            self.issues.append(ValidationIssue(
                severity='warning',
                category='config',
                message=f"Configured ny ({config_grid['ny']}) != CSV max y ({csv_max_y})",
                details={'config_ny': config_grid['ny'], 'csv_max_y': csv_max_y}
            ))

        # Check for gaps in grid
        occupied_cells = csv_parser.get_occupied_cells()
        expected_cells = {(x, y) for x in range(1, csv_max_x + 1) for y in range(1, csv_max_y + 1)}
        empty_cells = expected_cells - occupied_cells

        if empty_cells:
            empty_count = len(empty_cells)
            total_count = len(expected_cells)
            empty_percentage = (empty_count / total_count) * 100

            self.issues.append(ValidationIssue(
                severity='info',
                category='csv',
                message=f"{empty_count} empty cells ({empty_percentage:.1f}%) in grid",
                details={
                    'empty_count': empty_count,
                    'total_count': total_count,
                    'empty_percentage': empty_percentage
                }
            ))

    def get_validation_report(self) -> Dict[str, Any]:
        """Generate comprehensive validation report.

        Returns:
            Dictionary with validation summary and detailed issues
        """
        errors = [issue for issue in self.issues if issue.severity == 'error']
        warnings = [issue for issue in self.issues if issue.severity == 'warning']
        infos = [issue for issue in self.issues if issue.severity == 'info']

        # Group issues by category
        by_category = {}
        for issue in self.issues:
            if issue.category not in by_category:
                by_category[issue.category] = []
            by_category[issue.category].append(issue)

        return {
            'summary': {
                'total_issues': len(self.issues),
                'errors': len(errors),
                'warnings': len(warnings),
                'infos': len(infos),
                'validation_passed': len(errors) == 0
            },
            'issues_by_severity': {
                'errors': [str(issue) for issue in errors],
                'warnings': [str(issue) for issue in warnings],
                'infos': [str(issue) for issue in infos]
            },
            'issues_by_category': {
                category: [str(issue) for issue in issues]
                for category, issues in by_category.items()
            },
            'all_issues': [
                {
                    'severity': issue.severity,
                    'category': issue.category,
                    'message': issue.message,
                    'details': issue.details or {}
                }
                for issue in self.issues
            ]
        }

    def print_validation_summary(self):
        """Print a human-readable validation summary."""
        report = self.get_validation_report()
        summary = report['summary']

        print(f"\n=== VALIDATION SUMMARY ===")
        print(f"Status: {'PASSED' if summary['validation_passed'] else 'FAILED'}")
        print(f"Total Issues: {summary['total_issues']}")
        print(f"Errors: {summary['errors']}")
        print(f"Warnings: {summary['warnings']}")
        print(f"Info: {summary['infos']}")

        if summary['errors'] > 0:
            print(f"\n=== ERRORS ===")
            for error in report['issues_by_severity']['errors']:
                print(f"  • {error}")

        if summary['warnings'] > 0:
            print(f"\n=== WARNINGS ===")
            for warning in report['issues_by_severity']['warnings']:
                print(f"  • {warning}")

        if summary['infos'] > 0:
            print(f"\n=== INFO ===")
            for info in report['issues_by_severity']['infos']:
                print(f"  • {info}")

    @property
    def has_errors(self) -> bool:
        """Check if validation has errors."""
        return any(issue.severity == 'error' for issue in self.issues)

    @property
    def has_warnings(self) -> bool:
        """Check if validation has warnings."""
        return any(issue.severity == 'warning' for issue in self.issues)