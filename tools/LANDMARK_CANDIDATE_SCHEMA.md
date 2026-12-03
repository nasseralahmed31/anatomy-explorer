# Landmark candidate export

The deltoid pilot exports two insertion-area surface patches from the original Z-Anatomy
source: `Deltoid muscle.el` on the left humerus and `Deltoid muscle.er` on the right.

The JSON uses schema version 1 and preserves vertices in `zanatomy_world_meters`.
The app must apply the exact same centering, scaling, and floor transform used for the
body GLBs before rendering the patch.

These patches represent muscle insertion footprints. They are not automatically renamed
as the deltoid tuberosity: the bony landmark label requires a separate anatomical visual
confirmation step. The export validation checks patch-to-humerus surface distance.
