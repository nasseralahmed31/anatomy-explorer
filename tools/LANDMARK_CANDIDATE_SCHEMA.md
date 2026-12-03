# Anatomical landmark import schema

The app accepts a versioned JSON document containing one or more surface patches.
The current pilot contains two deltoid muscle insertion footprints exported from the
original Z-Anatomy / BodyParts3D source.

## Coordinate contract

- `schema_version`: `1`
- `coordinate_space`: `gltf_y_up_meters`
- Coordinates are in metres, with glTF Y-up axes.
- The app applies the exact same centering, scaling, and floor transform used for the
  original GLB body meshes. Do not pre-center or re-scale imported coordinates.
- Each element contains a unique `id`, a `side`, a `target_bone`, `vertices`,
  and indexed triangular `triangles`.

## Validation requirements

- Every vertex must contain exactly three finite numbers.
- Every triangle must contain three integer indices within the vertex array.
- Element IDs must be unique within the document.
- The coordinate space must be supported; unknown coordinate spaces are rejected.
- Source-to-bone distance measurements are retained in `validation` for review.
- Missing elements in a later import must not imply deletion of previously published
  elements; merging and publishing are separate operations.

## Deltoid pilot status

The pilot patches are the original source meshes `Deltoid muscle.el` and
`Deltoid muscle.er`, attached to `Humerus.l` and `Humerus.r` respectively.
All patch vertices are within 1 mm of the corresponding source humerus surface
(median distance 0.236 mm). This geometric check validates proximity to the bone,
not the anatomical correctness of the insertion boundary. The runtime overlay is
implemented, but visual placement has not yet been accepted as anatomically exact.

These are muscle insertion footprints. They are not automatically renamed as the
deltoid tuberosity: the exact bony landmark boundary still requires separate
anatomical confirmation.


## Bulk muscle attachment overlay dataset (3 Dec 2026)

The prototype branch now includes 662 exported muscle origin/insertion surface patches from the Z-Anatomy `2: Muscular insertions` collection in `public/data/landmarks.json`, in addition to the two deltoid pilot patches. The exporter checks each evaluated patch against its direct parent bone/cartilage mesh and includes a patch only when every vertex is within 3 mm of that target surface. In this run, 662 of 705 source patches passed; 43 were excluded.

This proximity test is a geometric quality filter, not an independent anatomical validation of the named attachment footprint. The UI therefore labels the overlay as experimental. The original GLB anatomy assets are unchanged. The overlay toggle displays the imported patches together; this dataset is limited to muscle attachment patches and does not yet represent every named bony, joint, neurovascular, or visceral landmark in Z-Anatomy.
