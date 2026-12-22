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
1. **It can't tell a living face from a good printed photo or a screen.** Supervisors should look at some selfies each week.
2. Twins and close relatives can pass for each other.
3. If the face check itself is broken, punches are accepted and marked. Nobody is stopped from working by our fault.

## Models
Both come from the OpenCV Zoo and are checked against fixed checksums by `backend/scripts/get_face_models.py`.

| Model | Job | Licence |
|---|---|---|
| YuNet | finds the face | MIT |
| SFace | makes the numbers | Apache 2.0 |

Changing a model means every person adds the face again, because the numbers are not comparable. The version is saved with each template.

## Before real employees use it
Ask a lawyer about consent, how long to keep faces, and what to offer people who say no.
