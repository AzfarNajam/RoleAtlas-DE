# RoleAtlas DE

A local job board for security, embedded systems, infrastructure, software testing and support roles in Germany. Browse without an account. Search by city or keyword, filter by contract and work arrangement, and save interesting roles in your browser.

![Desktop search with fictional roles](snapshots/board.png)

## Run in under a minute

Use Python 3.11+ with its standard library. Run these commands from the repository root. On Windows use `py -3` if that is your Python launcher.

```sh
python atlas.py --open
```

This starts the **offline demo** at [127.0.0.1:8791](http://127.0.0.1:8791/). All 12 sample roles are fictional. Try selecting Internship and then Hybrid, or save a job and reload. Stop with Ctrl+C.

### Browse recent jobs

```sh
python atlas.py --live --open
```

Live mode uses [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) and [Ashby public job postings](https://developers.ashbyhq.com/docs/public-job-posting-api) from Eye Security, SoSafe, DataGuard, Filigran and Enpal. No keys or paid services. The server checks up to five recent general pages and one request per employer when the cache is six hours old and every six hours while running. The browser checks the local snapshot every minute. **Reload** reads the local snapshot without forcing an API call. To populate the cache once without starting a server, run `python atlas.py --refresh`.

### Find placements

Select **Security internships**, **Remote security** or **Students & theses**, then narrow by keyword, city or job type. Quick searches reset other filters. A thesis under an internship contract appears in both groups. Remote security requires a German location signal and excludes hybrid and conditional arrangements. The city vocabulary is conservative and may miss smaller towns.

**Security first** sorts by opportunity type, language signals, geography and seniority. It is independent of any personal profile. Unknown language is not evidence that German is optional. German and English search terms such as Praktikum and internship are mapped together.

The local live view supplements automated sources with dated entries in `site/reviewed.json`. These include standing invitations. Recheck each employer page before applying. Entries disappear after 14 days unless manually reverified. A feed update never resets a manual review date. Review the destination domain before adding it to the client allowlist. Do not copy private notes or tracking links into this file.

A completely failed refresh preserves the last successful snapshot. A partial failure keeps affected results marked stale for up to 24 hours at refresh time. With no cache the board shows a labeled demo. Dates refer to source records or a labeled review. Confirm availability, work location, eligibility and requirements with the employer before applying.

## How it works

| Component | Responsibility |
|---|---|
| atlas.py | Fixed-host HTTPS fetch, bilingual title classification, deduplication by listing URL, atomic cache and loopback server |
| site/ | Responsive UI, text-only rendering of job data, local filters and bookmarks |
| test_atlas.py | Offline checks for classification, network boundaries, caching and safe serving |

Filters within a group are alternatives. Filters from different groups must all match. Counts in the sidebar refer to the full snapshot. Bookmarks persist per browser and origin. Only saved vacancies still in the snapshot appear in Saved. Demo and live bookmarks are separate.

<details>
<summary>Explore more screenshots</summary>

![Job detail](snapshots/detail.png)
<img src="snapshots/mobile.png" width="320" alt="Mobile job explorer with fictional listings">
</details>

## Development

```sh
python -B -m unittest -v
```

The current release is a single-user local browser. It has no application automation, remote database, analytics or profile upload. Titles and source labels can miss relevant jobs. Remote does not confirm eligibility in Germany. Absence from the latest snapshot does not establish closure. Planned improvements include better internship coverage, verified employer links and clearer location signals.

See [security and data boundaries](SECURITY.md) before adding a source or deploying a fork.
