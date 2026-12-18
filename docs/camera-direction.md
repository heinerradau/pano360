# Camera direction

Write a target, a time interval, a screen position and a zoom intention for
every shot. First aim the virtual camera in the sphere. The optional framing
pass can only move inside that rendered view. Leave enough margin for it.

| Attention | Framing decision | Inspect |
|---|---|---|
| Speaker | Place eyes near the upper third, keep headroom and looking room | Turning, leaning, hats, second faces |
| Demonstration | Keep head and work surface together until the hands take over | Empty wall, cropped tool tip, missing action |
| Sign or building | Lock a textured patch, place text high enough for context | Drifting verticals, foreground occlusion |
| Street or water | Level using gravity and a reliable distant reference | Walking sway, sloping shore, rolling pan |
| Artwork | Follow the sheet as it moves down, then hold the entire image | Corners, glare, UI overlap, motion blur |

Use flat views for straight lines. Try a short stereographic wide shot for
spatial context. Avoid prolonged distortion of faces. A full turn needs
intermediate yaw keys so the shortest-path interpolation keeps turning.
Carry the viewer from subject to surroundings to subject with a reason to
stop at each view. Ease into the final detail. If the pan crosses an arm near
the lens, try another angle, a cutaway or another take.

## Tracking and horizon

1. Check horizon and stabilization first. Generate the motion sidecar from
   the original using the [IMU commands](../README.md#horizon-stabilization-tracking-horizont).
   Use the same time origin for the proxy. Residual roll correction depends
   on reliable lines. Avoid leveling a tilted camera by rotating a leaning person.
2. Use [face or anchor framing](../README.md#automatic-framing-for-one-shot)
   when a crop can follow the motion. A face detector cannot identify a
   particular person. Mark a distinctive patch for a non-face target.
   Reacquire after an occlusion. For larger excursions, move the spherical view.
3. For an intended stationary shot try
   `"framing":{"mode":"architecture","lock_background":true,"rect":[0.1,0.12,0.8,0.33]}`.
   Choose stable facade details. Exclude crowds and moving vehicles. Disable
   the lock during a deliberate pan. Check residual drift against fixed points.
4. Use [timed targets](../README.md#change-subjects-during-a-shot) to move
   from the speaker to the object. Rectangles refer to the uncorrected flat
   view. Re-select them for each aspect ratio. Inspect start, midpoint,
   direction changes, seam crossings and end at playback speed.
