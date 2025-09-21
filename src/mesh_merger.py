"""STL mesh merging functionality for ceiling generator."""

import logging
import numpy as np
from typing import List, Tuple, Dict, Any
from stl import mesh
import os

from .config import Config
from .csv_parser import FeaturePlacement


class MeshMergeError(Exception):
    """Mesh merging error."""
    pass


class MeshMerger:
    """Handles merging of STL meshes for ceiling generation."""

    def __init__(self, config: Config):
        """Initialize mesh merger.

        Args:
            config: Configuration object
        """
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.merge_method = config.merge_settings['method']
        self.recompute_normals = config.merge_settings['recompute_normals']
        self.chunk_write = config.merge_settings['chunk_write']

    def merge_meshes(
        self,
        ceiling_tiles: List[Tuple[int, int, mesh.Mesh]],
        feature_rings: List[Tuple[FeaturePlacement, mesh.Mesh]]
    ) -> mesh.Mesh:
        """Merge ceiling tiles and feature rings into a single mesh.

        Args:
            ceiling_tiles: List of (x, y, mesh) tuples for ceiling tiles
            feature_rings: List of (FeaturePlacement, mesh) tuples for feature rings

        Returns:
            Merged mesh

        Raises:
            MeshMergeError: If merging fails
        """
        if not ceiling_tiles:
            raise MeshMergeError("No ceiling tiles provided for merging")

        self.logger.info(
            f"Merging {len(ceiling_tiles)} ceiling tiles and {len(feature_rings)} feature rings"
        )

        try:
            if self.merge_method == 'concat':
                return self._merge_by_concatenation(ceiling_tiles, feature_rings)
            else:
                raise MeshMergeError(f"Unsupported merge method: {self.merge_method}")

        except Exception as e:
            raise MeshMergeError(f"Failed to merge meshes: {e}")

    def _merge_by_concatenation(
        self,
        ceiling_tiles: List[Tuple[int, int, mesh.Mesh]],
        feature_rings: List[Tuple[FeaturePlacement, mesh.Mesh]]
    ) -> mesh.Mesh:
        """Merge meshes by concatenating all triangles.

        Excludes ceiling tiles at locations where features are placed,
        using only the feature rings at those locations.

        Args:
            ceiling_tiles: List of (x, y, mesh) tuples for ceiling tiles
            feature_rings: List of (FeaturePlacement, mesh) tuples for feature rings

        Returns:
            Merged mesh
        """
        all_meshes = []
        mesh_info = []

        # Get set of coordinates where features are placed
        feature_coordinates = {(placement.x, placement.y) for placement, _ in feature_rings}

        # Add ceiling tiles only where no features are placed
        excluded_count = 0
        for x, y, tile_mesh in ceiling_tiles:
            if (x, y) not in feature_coordinates:
                all_meshes.append(tile_mesh)
                mesh_info.append(f"ceiling_x{x}_y{y}")
            else:
                excluded_count += 1

        self.logger.info(f"Excluded {excluded_count} ceiling tiles at feature locations")

        # Add feature rings (these replace the ceiling tiles at feature locations)
        for placement, ring_mesh in feature_rings:
            all_meshes.append(ring_mesh)
            mesh_info.append(f"{placement.type}_ring_x{placement.x}_y{placement.y}")

        # Calculate total triangle count
        total_triangles = sum(len(m.vectors) for m in all_meshes)
        self.logger.info(f"Total triangles to merge: {total_triangles}")

        if total_triangles == 0:
            raise MeshMergeError("No triangles found in input meshes")

        # Create merged mesh
        merged_mesh = mesh.Mesh(np.empty(total_triangles, dtype=mesh.Mesh.dtype))

        # Concatenate all triangles
        current_index = 0
        for i, mesh_obj in enumerate(all_meshes):
            triangle_count = len(mesh_obj.vectors)
            if triangle_count > 0:
                end_index = current_index + triangle_count
                merged_mesh.vectors[current_index:end_index] = mesh_obj.vectors
                current_index = end_index

                self.logger.debug(
                    f"Added {triangle_count} triangles from {mesh_info[i]}"
                )

        # Recompute normals if requested
        if self.recompute_normals:
            self.logger.info("Recomputing mesh normals")
            merged_mesh.normals[:] = 0  # Clear existing normals
            merged_mesh.update_normals()

        self.logger.info(f"Successfully merged mesh with {len(merged_mesh.vectors)} triangles")
        return merged_mesh

    def save_merged_mesh(self, merged_mesh: mesh.Mesh, output_path: str) -> Dict[str, Any]:
        """Save merged mesh to STL file with optional chunked writing.

        Args:
            merged_mesh: Mesh to save
            output_path: Output file path

        Returns:
            Dictionary with save statistics

        Raises:
            MeshMergeError: If saving fails
        """
        try:
            # Ensure output directory exists
            output_dir = os.path.dirname(output_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)

            self.logger.info(f"Saving merged mesh to: {output_path}")

            if self.chunk_write and len(merged_mesh.vectors) > 10000:
                # Use chunked writing for large meshes
                self._save_mesh_chunked(merged_mesh, output_path)
            else:
                # Standard save
                merged_mesh.save(output_path)

            # Get file size
            file_size = os.path.getsize(output_path)

            save_stats = {
                'output_path': output_path,
                'triangle_count': len(merged_mesh.vectors),
                'file_size_bytes': file_size,
                'file_size_mb': file_size / (1024 * 1024),
                'bounds': {
                    'min': merged_mesh.min_.tolist(),
                    'max': merged_mesh.max_.tolist()
                }
            }

            self.logger.info(
                f"Saved mesh: {save_stats['triangle_count']} triangles, "
                f"{save_stats['file_size_mb']:.2f} MB"
            )

            return save_stats

        except Exception as e:
            raise MeshMergeError(f"Failed to save merged mesh: {e}")

    def _save_mesh_chunked(self, merged_mesh: mesh.Mesh, output_path: str):
        """Save mesh using chunked writing to reduce memory usage.

        Args:
            merged_mesh: Mesh to save
            output_path: Output file path
        """
        chunk_size = 5000  # Triangles per chunk
        total_triangles = len(merged_mesh.vectors)

        self.logger.info(f"Using chunked write with chunk size: {chunk_size}")

        # Create a temporary mesh for chunked saving
        # Note: numpy-stl doesn't directly support chunked writing,
        # so we'll fall back to regular save for now
        # This could be optimized in the future with custom STL writing
        merged_mesh.save(output_path)

    def validate_merged_mesh(self, merged_mesh: mesh.Mesh) -> Dict[str, Any]:
        """Validate the merged mesh for common issues.

        Args:
            merged_mesh: Mesh to validate

        Returns:
            Dictionary with validation results
        """
        validation_results = {
            'is_valid': True,
            'warnings': [],
            'errors': [],
            'statistics': {}
        }

        try:
            # Basic statistics
            triangle_count = len(merged_mesh.vectors)
            validation_results['statistics'] = {
                'triangle_count': triangle_count,
                'bounds': {
                    'min': merged_mesh.min_.tolist(),
                    'max': merged_mesh.max_.tolist()
                }
            }

            # Check for empty mesh
            if triangle_count == 0:
                validation_results['errors'].append("Merged mesh is empty")
                validation_results['is_valid'] = False
                return validation_results

            # Check for degenerate triangles
            areas = merged_mesh.areas
            degenerate_count = np.sum(areas < 1e-10)
            if degenerate_count > 0:
                validation_results['warnings'].append(
                    f"Found {degenerate_count} degenerate triangles"
                )

            # Check for invalid coordinates
            if np.any(~np.isfinite(merged_mesh.vectors)):
                validation_results['errors'].append(
                    "Found invalid coordinates (NaN/Inf) in merged mesh"
                )
                validation_results['is_valid'] = False

            # Check mesh bounds
            bounds_min = merged_mesh.min_
            bounds_max = merged_mesh.max_
            bounds_size = bounds_max - bounds_min

            validation_results['statistics']['bounds_size'] = bounds_size.tolist()

            # Warn about very large or very small meshes
            max_dimension = np.max(bounds_size)
            if max_dimension > 10000:
                validation_results['warnings'].append(
                    f"Very large mesh detected (max dimension: {max_dimension:.2f})"
                )
            elif max_dimension < 0.1:
                validation_results['warnings'].append(
                    f"Very small mesh detected (max dimension: {max_dimension:.6f})"
                )

            # Calculate volume and surface area
            try:
                volume, _, _ = merged_mesh.get_mass_properties()
                surface_area = np.sum(areas)
                validation_results['statistics']['volume'] = volume
                validation_results['statistics']['surface_area'] = surface_area
            except Exception as e:
                validation_results['warnings'].append(
                    f"Could not calculate mass properties: {e}"
                )

        except Exception as e:
            validation_results['errors'].append(f"Validation failed: {e}")
            validation_results['is_valid'] = False

        return validation_results

    def get_merge_summary(
        self,
        ceiling_tiles: List[Tuple[int, int, mesh.Mesh]],
        feature_rings: List[Tuple[FeaturePlacement, mesh.Mesh]],
        merged_mesh: mesh.Mesh
    ) -> Dict[str, Any]:
        """Generate a summary of the merge operation.

        Args:
            ceiling_tiles: Original ceiling tiles
            feature_rings: Original feature rings
            merged_mesh: Result of merge

        Returns:
            Dictionary with merge summary
        """
        ceiling_triangles = sum(len(mesh_obj.vectors) for _, _, mesh_obj in ceiling_tiles)
        ring_triangles = sum(len(mesh_obj.vectors) for _, mesh_obj in feature_rings)
        total_input_triangles = ceiling_triangles + ring_triangles
        output_triangles = len(merged_mesh.vectors)

        return {
            'input_components': {
                'ceiling_tiles': len(ceiling_tiles),
                'feature_rings': len(feature_rings),
                'total_meshes': len(ceiling_tiles) + len(feature_rings)
            },
            'triangle_counts': {
                'ceiling_triangles': ceiling_triangles,
                'ring_triangles': ring_triangles,
                'total_input': total_input_triangles,
                'output': output_triangles,
                'difference': output_triangles - total_input_triangles
            },
            'merge_settings': {
                'method': self.merge_method,
                'recompute_normals': self.recompute_normals,
                'chunk_write': self.chunk_write
            }
        }