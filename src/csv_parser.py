"""CSV placement file parser for ceiling generator."""

import pandas as pd
from typing import List, Dict, Tuple, Set
from dataclasses import dataclass


class CSVParseError(Exception):
    """CSV parsing error."""
    pass


@dataclass
class FeaturePlacement:
    """Represents a feature placement from CSV."""
    name: str
    type: str
    x: int
    y: int

    def __post_init__(self):
        """Validate placement data after initialization."""
        if self.x < 1 or self.y < 1:
            raise CSVParseError(f"Invalid coordinates: x={self.x}, y={self.y}. Must be >= 1")

        valid_types = {'acinlet', 'acoutlet', 'vinlet', 'voutlet'}
        if self.type not in valid_types:
            raise CSVParseError(f"Invalid type '{self.type}'. Must be one of: {valid_types}")


class CSVParser:
    """Parser for CSV placement files."""

    REQUIRED_COLUMNS = {'name', 'type', 'x', 'y'}
    VALID_TYPES = {'acinlet', 'acoutlet', 'vinlet', 'voutlet'}

    def __init__(self, csv_path: str):
        """Initialize CSV parser.

        Args:
            csv_path: Path to CSV file

        Raises:
            CSVParseError: If CSV file is invalid
        """
        self.csv_path = csv_path
        self._df = self._load_csv()
        self._validate_csv()
        self.placements = self._parse_placements()

    def _load_csv(self) -> pd.DataFrame:
        """Load CSV file into DataFrame."""
        try:
            df = pd.read_csv(self.csv_path)
            return df
        except FileNotFoundError:
            raise CSVParseError(f"CSV file not found: {self.csv_path}")
        except pd.errors.EmptyDataError:
            raise CSVParseError(f"CSV file is empty: {self.csv_path}")
        except Exception as e:
            raise CSVParseError(f"Error reading CSV file: {e}")

    def _validate_csv(self):
        """Validate CSV structure and content."""
        # Check required columns
        missing_cols = self.REQUIRED_COLUMNS - set(self._df.columns)
        if missing_cols:
            raise CSVParseError(f"Missing required columns: {missing_cols}")

        # Check for empty DataFrame
        if self._df.empty:
            raise CSVParseError("CSV file contains no data rows")

        # Check for missing values in required columns
        for col in self.REQUIRED_COLUMNS:
            if self._df[col].isna().any():
                raise CSVParseError(f"Column '{col}' contains missing values")

        # Validate coordinate columns are numeric
        for coord_col in ['x', 'y']:
            if not pd.api.types.is_numeric_dtype(self._df[coord_col]):
                raise CSVParseError(f"Column '{coord_col}' must contain numeric values")

        # Validate types
        invalid_types = set(self._df['type']) - self.VALID_TYPES
        if invalid_types:
            raise CSVParseError(f"Invalid feature types found: {invalid_types}")

        # Check coordinates are positive integers
        for coord_col in ['x', 'y']:
            if (self._df[coord_col] < 1).any():
                raise CSVParseError(f"All {coord_col} coordinates must be >= 1 (1-based indexing)")

            # Check if coordinates are integers (allowing float that are whole numbers)
            non_integers = self._df[coord_col] % 1 != 0
            if non_integers.any():
                raise CSVParseError(f"All {coord_col} coordinates must be integers")

    def _parse_placements(self) -> List[FeaturePlacement]:
        """Parse DataFrame into FeaturePlacement objects."""
        placements = []
        for _, row in self._df.iterrows():
            placement = FeaturePlacement(
                name=str(row['name']),
                type=str(row['type']),
                x=int(row['x']),
                y=int(row['y'])
            )
            placements.append(placement)
        return placements

    def get_grid_dimensions(self) -> Tuple[int, int]:
        """Get grid dimensions based on maximum coordinates.

        Returns:
            Tuple of (max_x, max_y)
        """
        max_x = int(self._df['x'].max())
        max_y = int(self._df['y'].max())
        return max_x, max_y

    def get_occupied_cells(self) -> Set[Tuple[int, int]]:
        """Get set of all occupied grid cells.

        Returns:
            Set of (x, y) tuples for occupied cells
        """
        return {(int(row['x']), int(row['y'])) for _, row in self._df.iterrows()}

    def get_features_at_cell(self, x: int, y: int) -> List[FeaturePlacement]:
        """Get all features at a specific grid cell.

        Args:
            x, y: Grid coordinates (1-based)

        Returns:
            List of FeaturePlacement objects at the specified cell
        """
        return [p for p in self.placements if p.x == x and p.y == y]

    def get_all_cells_with_features(self) -> Dict[Tuple[int, int], List[FeaturePlacement]]:
        """Get mapping of all cells to their features.

        Returns:
            Dictionary mapping (x, y) tuples to lists of FeaturePlacement objects
        """
        cell_features = {}
        for placement in self.placements:
            cell_key = (placement.x, placement.y)
            if cell_key not in cell_features:
                cell_features[cell_key] = []
            cell_features[cell_key].append(placement)
        return cell_features

    def get_feature_types_summary(self) -> Dict[str, int]:
        """Get summary of feature types and their counts.

        Returns:
            Dictionary mapping feature types to their counts
        """
        return self._df['type'].value_counts().to_dict()

    def validate_name_consistency(self) -> List[str]:
        """Validate that feature names follow expected pattern.

        Returns:
            List of validation warnings (empty if all names are consistent)
        """
        warnings = []
        for placement in self.placements:
            expected_name = f"{placement.type}_x{placement.x}_y{placement.y}"
            if placement.name != expected_name:
                warnings.append(
                    f"Name mismatch: '{placement.name}' expected '{expected_name}' "
                    f"at ({placement.x}, {placement.y})"
                )
        return warnings

    @property
    def feature_count(self) -> int:
        """Total number of features."""
        return len(self.placements)

    @property
    def unique_cells_count(self) -> int:
        """Number of unique cells containing features."""
        return len(self.get_occupied_cells())