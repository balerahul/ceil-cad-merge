"""STL file loading and validation for ceiling generator."""

import os
import logging
from typing import List, Dict, Optional, Tuple
from stl import mesh
import numpy as np

from .config import Config
from .csv_parser import FeaturePlacement


class STLLoadError(Exception):
    """STL loading error."""
    pass


class STLLoader:
    """Loads and validates STL files for ceiling generation."""

    def __init__(self, config: Config):
        """Initialize STL loader.

        Args:
            config: Configuration object
        """
        self.config = config
        self.logger = logging.getLogger(__name__)
        self._cached_meshes: Dict[str, mesh.Mesh] = {}

    def _load_stl_file(self, file_path: str, cache_key: Optional[str] = None) -> mesh.Mesh:
        """Load STL file with optional caching.

        Args:
            file_path: Path to STL file
            cache_key: Optional cache key for mesh

        Returns:
            Loaded mesh object

        Raises:
            STLLoadError: If file cannot be loaded
        """
        # Check cache first
        if cache_key and cache_key in self._cached_meshes:
            self.logger.debug(f"Using cached mesh for {cache_key}")
            return self._cached_meshes[cache_key]

        if not os.path.exists(file_path):
            raise STLLoadError(f"STL file not found: {file_path}")

        try:
            stl_mesh = mesh.Mesh.from_file(file_path)
            self.logger.debug(f"Loaded STL: {file_path} ({len(stl_mesh.vectors)} triangles)")

            # Cache if requested
            if cache_key:
                self._cached_meshes[cache_key] = stl_mesh

            return stl_mesh

        except Exception as e:
            raise STLLoadError(f"Failed to load STL file {file_path}: {e}")

    def _validate_mesh(self, stl_mesh: mesh.Mesh, file_path: str):
        """Validate mesh properties.

        Args:
            stl_mesh: Mesh to validate
            file_path: File path for error reporting

        Raises:
            STLLoadError: If mesh is invalid
        """
        if len(stl_mesh.vectors) == 0:
            raise STLLoadError(f"Empty mesh in file: {file_path}")

        # Check for degenerate triangles
        areas = stl_mesh.areas
        degenerate_count = np.sum(areas < 1e-10)
        if degenerate_count > 0:
            self.logger.warning(
                f"Found {degenerate_count} degenerate triangles in {file_path}"
            )

        # Check for NaN or infinite values
        if np.any(~np.isfinite(stl_mesh.vectors)):
            raise STLLoadError(f"Invalid vertex coordinates (NaN/Inf) in file: {file_path}")

    def load_ceiling_tile(self, x: int, y: int) -> mesh.Mesh:
        """Load ceiling tile STL for given coordinates.

        Args:
            x, y: Grid coordinates (1-based)

        Returns:
            Loaded ceiling mesh

        Raises:
            STLLoadError: If no ceiling tile can be loaded
        """
        possible_paths = self.config.get_ceiling_file_path(x, y)
        cache_key = f"ceiling_{x}_{y}"

        # Try each possible path
        for file_path in possible_paths:
            if os.path.exists(file_path):
                try:
                    stl_mesh = self._load_stl_file(file_path, cache_key)
                    self._validate_mesh(stl_mesh, file_path)
                    return stl_mesh
                except Exception as e:
                    self.logger.warning(f"Failed to load {file_path}: {e}")
                    continue

        # If we get here, no file was found
        raise STLLoadError(
            f"No ceiling tile found for coordinates ({x}, {y}). "
            f"Tried paths: {possible_paths}"
        )

    def load_ring_stl(self, feature_type: str, x: int, y: int) -> mesh.Mesh:
        """Load ring STL for given feature type and coordinates.

        Args:
            feature_type: Type of feature (acinlet, acoutlet, etc.)
            x, y: Grid coordinates (1-based)

        Returns:
            Loaded ring mesh

        Raises:
            STLLoadError: If ring STL cannot be loaded
        """
        file_path = self.config.get_ring_file_path(feature_type, x, y)
        cache_key = f"ring_{feature_type}_{x}_{y}"

        if not os.path.exists(file_path):
            if self.config.behavior['fail_on_missing_files']:
                raise STLLoadError(f"Ring STL not found: {file_path}")
            else:
                self.logger.warning(f"Ring STL not found (ignoring): {file_path}")
                return None

        stl_mesh = self._load_stl_file(file_path, cache_key)
        self._validate_mesh(stl_mesh, file_path)
        return stl_mesh

    def load_inner_stl(self, feature_type: str, x: int, y: int) -> mesh.Mesh:
        """Load inner STL for given feature type and coordinates.

        Args:
            feature_type: Type of feature (acinlet, acoutlet, etc.)
            x, y: Grid coordinates (1-based)

        Returns:
            Loaded inner mesh

        Raises:
            STLLoadError: If inner STL cannot be loaded
        """
        file_path = self.config.get_inner_file_path(feature_type, x, y)
        cache_key = f"inner_{feature_type}_{x}_{y}"

        if not os.path.exists(file_path):
            if self.config.behavior['fail_on_missing_files']:
                raise STLLoadError(f"Inner STL not found: {file_path}")
            else:
                self.logger.warning(f"Inner STL not found (ignoring): {file_path}")
                return None

        stl_mesh = self._load_stl_file(file_path, cache_key)
        self._validate_mesh(stl_mesh, file_path)
        return stl_mesh

    def load_all_ceiling_tiles(self, max_x: int, max_y: int) -> List[Tuple[int, int, mesh.Mesh]]:
        """Load all ceiling tiles for the grid.

        Args:
            max_x: Maximum x coordinate (1-based)
            max_y: Maximum y coordinate (1-based)

        Returns:
            List of tuples (x, y, mesh) for all loaded ceiling tiles

        Raises:
            STLLoadError: If any required ceiling tile cannot be loaded
        """
        ceiling_tiles = []
        missing_tiles = []

        for y in range(1, max_y + 1):
            for x in range(1, max_x + 1):
                try:
                    tile_mesh = self.load_ceiling_tile(x, y)
                    ceiling_tiles.append((x, y, tile_mesh))
                except STLLoadError as e:
                    missing_tiles.append((x, y, str(e)))

        if missing_tiles and self.config.behavior['fail_on_missing_files']:
            missing_list = [f"({x}, {y}): {error}" for x, y, error in missing_tiles]
            raise STLLoadError(
                f"Failed to load {len(missing_tiles)} ceiling tiles:\n" +
                "\n".join(missing_list)
            )

        self.logger.info(f"Loaded {len(ceiling_tiles)} ceiling tiles")
        if missing_tiles:
            self.logger.warning(f"Skipped {len(missing_tiles)} missing ceiling tiles")

        return ceiling_tiles

    def load_feature_stls(
        self,
        placements: List[FeaturePlacement]
    ) -> Tuple[List[Tuple[FeaturePlacement, mesh.Mesh]], List[Tuple[FeaturePlacement, str]]]:
        """Load all ring STLs for feature placements.

        Args:
            placements: List of feature placements

        Returns:
            Tuple of (successfully_loaded, failed_loads)
            - successfully_loaded: List of (FeaturePlacement, mesh) tuples
            - failed_loads: List of (FeaturePlacement, error_message) tuples
        """
        loaded_rings = []
        failed_loads = []

        for placement in placements:
            try:
                ring_mesh = self.load_ring_stl(placement.type, placement.x, placement.y)
                if ring_mesh is not None:
                    loaded_rings.append((placement, ring_mesh))
            except STLLoadError as e:
                failed_loads.append((placement, str(e)))

        self.logger.info(f"Loaded {len(loaded_rings)} ring STLs")
        if failed_loads:
            self.logger.warning(f"Failed to load {len(failed_loads)} ring STLs")

        return loaded_rings, failed_loads

    def get_inner_stl_paths(self, placements: List[FeaturePlacement]) -> List[Tuple[str, str]]:
        """Get source and destination paths for inner STL files.

        Args:
            placements: List of feature placements

        Returns:
            List of (source_path, destination_filename) tuples
        """
        inner_paths = []

        for placement in placements:
            source_path = self.config.get_inner_file_path(placement.type, placement.x, placement.y)
            if os.path.exists(source_path):
                dest_filename = f"{placement.type}_x{placement.x}_y{placement.y}.stl"
                inner_paths.append((source_path, dest_filename))
            else:
                self.logger.warning(f"Inner STL not found: {source_path}")

        return inner_paths

    def get_mesh_info(self, stl_mesh: mesh.Mesh) -> Dict[str, any]:
        """Get information about a mesh.

        Args:
            stl_mesh: Mesh to analyze

        Returns:
            Dictionary with mesh information
        """
        return {
            'triangle_count': len(stl_mesh.vectors),
            'bounds': {
                'min': stl_mesh.min_,
                'max': stl_mesh.max_
            },
            'volume': stl_mesh.get_mass_properties()[0] if len(stl_mesh.vectors) > 0 else 0,
            'surface_area': np.sum(stl_mesh.areas)
        }

    def clear_cache(self):
        """Clear the mesh cache to free memory."""
        self._cached_meshes.clear()
        self.logger.debug("Cleared mesh cache")