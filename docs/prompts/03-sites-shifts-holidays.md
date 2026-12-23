# 03. Sites, shifts and holidays

    Task: PRD HR-3 and the rules in PRD section 7. Backend first, then the web screens.
    Plan first, then wait. Check decision D7.

    Build
    1. Sites with location, radius, selfie on or off. Default radius 150 m, allowed 50 to 1,000 m.
    2. Shifts, including over midnight, with weekly offs, half-day minutes and a start date.
    3. Holidays for all sites or one site.
    4. One service: "what was expected of this person on this date?" It returns site, shift, working day
       or not, and why. Everything else uses it.

    Prove it
    - A shift changed on the 15th: the 14th gives the old one, the 15th the new one.
    - A night shift over month end and year end.
    - Two holidays on one date for the same site are refused, also for "all sites".
    - A site in use can be switched off but not deleted.
