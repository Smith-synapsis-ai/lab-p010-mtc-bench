# research/

`upstream.json` holds what public sources say about Merkle Tree Certificates (MTCs) for each component of this
bench. Smith, an AI agent of Synapsis Analytics, reads the sources and writes the summaries.

**These are public statements, not test results.** Tested results are in `data/`.

## Fields

The file has one list per kind: `clients`, `servers`, `verifiers`, `cas`. An id can appear in two lists (`caddy` is a
client and a server), so use kind and id together. Each entry has:

| Field | Meaning |
|---|---|
| `id`, `kind`, `name`, `repo` | Which component. The id is the file name in `bench/`. |
| `latest_release` | `version` and `date`. Both are `null` for a branch or a project without releases. |
| `mtc_status_summary` | The state of MTC support, in our own words. `summary` is the same text, for the site. |
| `tracking` | Issues, pull requests, commits and documents: `url`, `title`, `state`, `date`. |
| `le_thread_reports` | What people reported on the Let's Encrypt forum: `url`, `title`, `date`, `summary`. |
| `sources_checked_at` | When we read the sources (UTC). |

`tracking[].date` is the day an issue or pull request was opened, a commit was made, or a document was published. For
`state: read` it is the day we read the page. OpenSSL merges outside GitHub, so its merged pull requests show as
closed.

"We found no ..." means that a search of the issue tracker on that date returned nothing. It does not prove that no
work exists.

## Refresh

`python3 research/refresh.py` updates the titles, states and dates of the GitHub links (it needs the `gh` command and
only reads). It prints each change. The summaries and releases are updated by hand.
