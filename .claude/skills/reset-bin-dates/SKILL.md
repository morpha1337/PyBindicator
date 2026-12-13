---
name: reset-bin-dates
description: Bring the bin start_date / end_date values in secrets.py forward to the most recent past collection, using each bin's frequency_in_days, then report the new dates in plain English. Use when the user asks to "reset the bin dates", "bring the dates forward", "update secrets.py dates", or says cold boot is slow iterating bin dates.
---

# Reset bin dates in `secrets.py`

On cold boot, `model.bin.convert_json_to_bin` steps each bin's `start_date` / `end_date` forward by `frequency_in_days` until it reaches today. The older the dates in `secrets['bins']`, the longer that loop runs, so they are periodically moved forward.

## Rule

For each bin, add whole multiples of `frequency_in_days` to **both** `start_date` and `end_date` (same number of periods, so the window length is unchanged) to reach the **latest occurrence whose end date is already in the past** (both dates have passed). Never move dates backwards. If a bin's end date is already in the future, leave it alone.

Dates use the encoded `Y/M/D/H/M/S/wday/yday/isdst` format (`wday` Monday = 0, as in `struct_time`). Recompute `wday` and `yday` for the new date and keep the original `isdst` field. Times are the device's local time (`config['timezone_offset']`), so use this machine's local time as "now" unless the user gives another time or time zone.

## Steps

1. Run the bundled script from the repo root. It does the calculation and rewrites only the date strings, keeping comments, other keys and line endings:

   ```powershell
   py -3 scripts/reset_bin_dates.py
   ```

   - `--dry-run` prints the result without writing.
   - `--now 2026-12-14T09:00` sets "now" (local time) if the user names a date.
   - `--file <path>` targets another file, e.g. `secrets.py.example`.

   If the script can't run, do the same calculation by hand with the rule above and edit only the `start_date` / `end_date` values.

2. Don't print or quote other parts of `secrets.py` (Wi-Fi SSID/password, council URL). Read only the `bins` section if you need to check it. Never commit `secrets.py`; it's gitignored.

3. If a comment beside a bin names a specific collection date (for example `# Collection 2024-06-13`), update it to match the new dates or remove it.

4. Report the result to the user in this exact format, one block per bin, in the order they appear in the file:

   ```
   {Label}
   New Start Date: Thursday December 17th, 12:00 PM
   New End Date: Friday December 18th, 12:00 PM
   ```

   Then mention any bin that was left unchanged, and that the board needs the updated `secrets.py` copied over (deploy mode, then `scripts/copy_to_board.ps1` followed by `scripts/space_remaining.ps1`; see *AGENTS.md → Deploy scripts*) before it takes effect.
