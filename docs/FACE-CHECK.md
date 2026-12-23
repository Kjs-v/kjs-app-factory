# Face check

## What happens
1. The person reads what the face is used for and says yes. Then the phone takes one photo.
2. The server makes a list of 128 numbers from it (the template), encrypts it, and keeps it with the photo.
3. The supervisor or HR looks at the photo and approves it. Punches before that are accepted if the face matches, and marked "face photo not approved yet".
4. At each punch the selfie is compared with that one template. We never search among all people.
5. "Delete my face photo" removes the photo and the template at once. Then the supervisor punches for the person at sites that check faces.

It runs on our own server. No photo goes to another company.

## How good it is
Measured on 22 December 2026 on the public LFW photo collection (6,000 pairs), with the default limit of 0.40:

| | |
|---|---|
| The right person is refused | about 2.3 in 100 tries, then they try again |
| A stranger is accepted | about 4 in 10,000 pairs (2 in 10,000 over 26 million pairs) |
| Time | about 40 ms for one photo |

These are press photos, mostly of well-known people from Western countries. **Our own numbers can be worse**: Indian workers, helmets, dust, night light and cheap cameras were not measured. Measure again in the pilot with real, agreed photos before trusting "must match" everywhere.

The limit is a setting (`face.match_threshold`). Higher = fewer strangers, more real people refused.

## What it can't do
1. **With one selfie it can't tell a living face from a printed photo or a screen.** For sites where that matters, switch on the head turn (next part). Supervisors should look at some selfies each week in any case.
2. Twins and close relatives can pass for each other.
3. If the face check itself is broken, punches are accepted and marked. Nobody is stopped from working by our fault.

## Head turn: against printed photos
A setting per site ("Ask for a second selfie with the head turned"), off at first. The person takes the normal selfie, turns the head a little to either side, and takes a second one. The server checks that both show the same person, that the nose moved between the eyes, as it does on a real head, and that the second photo is more turned than the first (else one half-turned photo and its mirror image would pass). On a flat print, all points move together. The second photo is only looked at, never stored.

Measured on 23 December 2026 on LFW (900 people, 3,247 photos). The prints are simulated: a photo tilted or bent in front of a camera.

| | Passes |
|---|---|
| Real people, straight and then turned | about 92 in 100, then they try again |
| Flat print, tilted by 35 or 45 degrees | 0 of 150 |
| Flat print, tilted by 55 degrees | about 1 in 100 |
| Print bent like a pipe, turned by 35 degrees | about 1 in 100 |
| Print bent like a pipe, turned by 45 to 55 degrees | about 7 to 16 in 100 |

So it stops somebody who holds up a photo, but not somebody who practises with a bent one, plays a video, or has two photos (one straight, one turned). **It was not tried with real prints and real phones: do that in the pilot before relying on it.** The limits are `TURN`, `NARROW`, `FURTHER` and `SAME_TURNED` in `backend/app/modules/faces/engine.py`.

The page "Look closer" on the website helps with the rest: it lists people whose face only just matches, who are often refused, or who share one phone.

## Models
Both come from the OpenCV Zoo and are checked against fixed checksums by `backend/scripts/get_face_models.py`.

| Model | Job | Licence |
|---|---|---|
| YuNet | finds the face | MIT |
| SFace | makes the numbers | Apache 2.0 |

Changing a model means every person adds the face again, because the numbers are not comparable. The version is saved with each template.

## Before real employees use it
Ask a lawyer about consent, how long to keep faces, and what to offer people who say no.
