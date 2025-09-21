"""Configuration loader and validator for ceiling generator."""

import os
import yaml
from typing import Dict, List, Any, Optional
from datetime import datetime


class ConfigError(Exception):
    """Configuration validation error."""
    pass


class Config:
    """Configuration manager for ceiling generator."""

    def __init__(self, config_path: str):
        """Initialize configuration from YAML file.

        Args:
            config_path: Path to YAML configuration file

        Raises:
            ConfigError: If configuration is invalid
        """
        self.config_path = config_path
        self._data = self._load_config()
        self._validate_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        if not os.path.exists(self.config_path):
            raise ConfigError(f"Configuration file not found: {self.config_path}")

        try:
            with open(self.config_path, 'r') as f:
                data = yaml.safe_load(f)
            return data or {}
        except yaml.YAMLError as e:
            raise ConfigError(f"Invalid YAML configuration: {e}")

    def _validate_config(self):
        """Validate configuration structure and values."""
        required_sections = ['input', 'output']
        for section in required_sections:
            if section not in self._data:
                raise ConfigError(f"Missing required configuration section: {section}")

        # Validate type mappings
        if 'naming' in self._data and 'type_map' in self._data['naming']:
            valid_types = {'acinlet', 'acoutlet', 'vinlet', 'voutlet'}
            for type_name in self._data['naming']['type_map']:
                if type_name not in valid_types:
                    raise ConfigError(f"Invalid type in type_map: {type_name}")

    @property
    def grid(self) -> Dict[str, int]:
        """Grid configuration with defaults."""
        defaults = {
            'nx': None,  # Will be inferred from CSV if None
            'ny': None,  # Will be inferred from CSV if None
            'index_base': 1
        }
        grid_config = self._data.get('grid', {})
        defaults.update(grid_config)
        return defaults

    @property
    def templates(self) -> Dict[str, str]:
        """File naming templates."""
        defaults = {
            'ceiling': '{prefix}_x{x}_y{y}.stl',
            'ring': '{type}_ring_x{x}_y{y}.stl',
            'inner': '{type}_x{x}_y{y}.stl'
        }
        templates_config = self._data.get('templates', {})
        defaults.update(templates_config)
        return defaults

    @property
    def naming(self) -> Dict[str, Any]:
        """Naming configuration."""
        defaults = {
            'ceiling_prefixes': ['ceil', 'ciel'],
            'type_map': {
                'acinlet': {'sys': 'ac', 'io': 'inlet'},
                'acoutlet': {'sys': 'ac', 'io': 'outlet'},
                'vinlet': {'sys': 'v', 'io': 'inlet'},
                'voutlet': {'sys': 'v', 'io': 'outlet'}
            }
        }
        naming_config = self._data.get('naming', {})
        defaults.update(naming_config)
        return defaults

    @property
    def input_dirs(self) -> Dict[str, str]:
        """Input directory mappings."""
        return self._data['input']

    @property
    def csv_file(self) -> Optional[str]:
        """CSV file path from configuration."""
        return self._data.get('input', {}).get('csv_file')

    @property
    def merge_settings(self) -> Dict[str, Any]:
        """Merge operation settings."""
        defaults = {
            'method': 'concat',
            'recompute_normals': False,
            'chunk_write': True
        }
        merge_config = self._data.get('merge', {})
        defaults.update(merge_config)
        return defaults

    @property
    def output_settings(self) -> Dict[str, str]:
        """Output configuration."""
        defaults = {
            'dir': 'build/{stamp}_{label}',
            'ceiling_filename': 'ceiling_merged.stl',
            'parts_dirname': 'parts'
        }
        output_config = self._data.get('output', {})
        defaults.update(output_config)
        return defaults

    @property
    def behavior(self) -> Dict[str, Any]:
        """Behavior configuration."""
        defaults = {
            'assume_prepositioned': True,
            'collision_policy': 'error',
            'allow_multi_feature_per_cell': True,
            'fail_on_missing_files': True
        }
        behavior_config = self._data.get('behavior', {})
        defaults.update(behavior_config)
        return defaults

    @property
    def logging_config(self) -> Dict[str, str]:
        """Logging configuration."""
        defaults = {
            'level': 'INFO'
        }
        logging_config = self._data.get('logging', {})
        defaults.update(logging_config)
        return defaults

    def resolve_output_dir(self, csv_basename: str) -> str:
        """Resolve output directory with timestamp and label.

        Args:
            csv_basename: Base name of CSV file (without extension)

        Returns:
            Resolved output directory path
        """
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_template = self.output_settings['dir']
        return output_template.format(stamp=stamp, label=csv_basename)

    def get_ceiling_file_path(self, x: int, y: int) -> List[str]:
        """Get possible ceiling file paths for given coordinates.

        Args:
            x, y: Grid coordinates (1-based)

        Returns:
            List of possible file paths to try
        """
        template = self.templates['ceiling']
        prefixes = self.naming['ceiling_prefixes']
        ceiling_dir = self.input_dirs['ceiling_dir']

        paths = []
        for prefix in prefixes:
            filename = template.format(prefix=prefix, x=x, y=y)
            paths.append(os.path.join(ceiling_dir, filename))

        return paths

    def get_ring_file_path(self, feature_type: str, x: int, y: int) -> str:
        """Get ring file path for given feature type and coordinates.

        Args:
            feature_type: Type of feature (acinlet, acoutlet, etc.)
            x, y: Grid coordinates (1-based)

        Returns:
            Ring file path
        """
        template = self.templates['ring']
        feature_dir = self.input_dirs.get(f'{feature_type}_dir')
        if not feature_dir:
            raise ConfigError(f"No input directory configured for type: {feature_type}")

        filename = template.format(type=feature_type, x=x, y=y)
        return os.path.join(feature_dir, filename)

    def get_inner_file_path(self, feature_type: str, x: int, y: int) -> str:
        """Get inner file path for given feature type and coordinates.

        Args:
            feature_type: Type of feature (acinlet, acoutlet, etc.)
            x, y: Grid coordinates (1-based)

        Returns:
            Inner file path
        """
        template = self.templates['inner']
        feature_dir = self.input_dirs.get(f'{feature_type}_dir')
        if not feature_dir:
            raise ConfigError(f"No input directory configured for type: {feature_type}")

        filename = template.format(type=feature_type, x=x, y=y)
        return os.path.join(feature_dir, filename)