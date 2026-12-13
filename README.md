# Creator Fieldbook

Research videos, find viewer questions and check your channel results from Codex or Claude Code.
Creator Fieldbook is a local [MCP](https://modelcontextprotocol.io/) server. All 22 MCP tools are read-only.
Enable only the groups you need. After [installation](#start-without-credentials), run
[interactive setup](#interactive-setup) to add a YouTube key or connect channels.

| Group | What you can do | What you need |
| --- | --- | --- |
| Public YouTube | Search, check views, inspect uploads and read comments | A restricted YouTube Data API v3 key |
| Studio | Read performance, search terms, audience, retention and thumbnail results | Google desktop OAuth for your channel |
| Google Trends | Prepare a YouTube Search comparison, read a Trends export or check Google Search topics | No key |
| Status | Check enabled tools and request counts | No key |

**Current limits.** The Google Trends link opens a chart. It contains no measurements.
The public feed shows Google Search topics. Studio uses the official APIs directly.

## Start without credentials

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [GitHub CLI](https://cli.github.com/).
Use Python 3.11 or later. Run these commands in a terminal.

```sh
gh repo clone luvk1412/creator-fieldbook
cd creator-fieldbook
uv sync --locked --no-dev
.venv/bin/creator-fieldbook --help
```

Choose one or both clients. Run the command from the repository root.
On Windows use the executable under `.venv\Scripts`.

**Codex**

```sh
codex mcp add fieldbook -- "$PWD/.venv/bin/creator-fieldbook" serve
```

**Claude Code**

```sh
claude mcp add --scope user --transport stdio fieldbook -- "$PWD/.venv/bin/creator-fieldbook" serve
```

Restart the client. Ask it to call `fieldbook_status`. You should see three tools.
Try “Prepare a YouTube Search comparison for airport bus and airport metro in the UAE.”

To add other groups, use the options below when you register the server.
If you already registered it, edit only its entry. Keep your other servers unchanged.
The client starts the server. If you run `serve` in a terminal, it waits for MCP messages.

## Enable YouTube

Read the [privacy notice](PRIVACY.md) and [YouTube Terms of Service](https://www.youtube.com/t/terms) first.
Enable YouTube access only if you agree to both. Use a dedicated [Google Cloud project](https://console.cloud.google.com/).
Never share a project key or use several projects to avoid quota limits.

### Interactive setup

Use this command in a terminal. Run it again to add more channels.

```sh
.venv/bin/creator-fieldbook setup
```

**1. Public research (optional)**

Enable [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com).
Create a key in [Credentials](https://console.cloud.google.com/apis/credentials) and restrict it to this API.

Setup checks `YOUTUBE_API_KEY` first, then the key in the system credential store.
It sends a small [region list request](https://developers.google.com/youtube/data/reference/rest/v3/i18nRegions/list).
A valid key skips the public data prompts. Otherwise, choose whether to enable public research.
Enter the key at the hidden prompt. Setup saves it only after Google accepts it.
A network or quota error leaves the saved key unchanged.

Use `--youtube` after `serve` to enable public research.
The environment variable takes priority. Remove an invalid environment value before using the stored key.
If you use an environment variable with Codex, add `env_vars = ["YOUTUBE_API_KEY"]` to the server entry.
Keep the key out of commands, Git, chat and MCP settings.

**2. Studio access (optional)**

Enable the Data API and [YouTube Analytics API](https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com).
Configure [Google Auth Platform](https://console.cloud.google.com/auth/overview).
If the app is in testing, add your Google account as a test user.
Create a **Desktop app** OAuth client. Keep the downloaded JSON file outside Git.

Setup checks `~/.config/fieldbook/client.json` and then the file path saved during a previous setup.
If neither file is valid, enter the path to your desktop JSON file. Setup saves only the path.
Press Enter at this prompt to finish without adding channels.

Choose whether to add a channel or finish. Each sign-in opens your browser.
Check the channel link and confirm the profile name before you save.
Setup asks again after each attempt. Sign in separately for each channel, even if they share a Google account.

The two permissions are `youtube.readonly` and `yt-analytics.readonly`.
They allow nonfinancial reports. They do not authorize video edits or deletion.
Use macOS Keychain, Windows Credential Manager, Secret Service or KWallet.
For access removal, see [PRIVACY.md](PRIVACY.md).

### Sign in once

```sh
.venv/bin/creator-fieldbook login
```

This command uses the configured desktop JSON file. If it is missing or invalid, run `creator-fieldbook setup` first.
Fieldbook uses the lowercase YouTube handle without `@` as the default profile name.
It uses the channel ID if the handle cannot be used. Use `login main` to specify a name.
Profile names accept 1 to 50 ASCII letters, digits, hyphens or underscores.
Use `login main --client /path/to/client.json` to select a file for one sign-in only.
Neither command replaces an existing profile.

### Enable profiles in your MCP client

Setup and login save credentials. They leave MCP client settings unchanged.
The registration commands above apply to all your projects. For private Studio reports, you can limit
Fieldbook to one project. Use that project's Codex settings or Claude Code's local scope.
Keep personal profile names and computer-specific paths out of shared Git commits.
Add `--profile NAME` to the server arguments for each profile you want to use.
For example, use these arguments for public research and two Studio profiles named `main` and `second`.
Omit `--youtube` for Studio alone.

```json
["serve", "--youtube", "--profile", "main", "--profile", "second"]
```

Restart the MCP client. Call `studio_list_channels` to see the enabled profile names and channel IDs.

- With one channel, you can omit `channel` in all Studio reports.
- With multiple channels, specify a profile name or channel ID in each report.
  For example, use `{"channel": "second", "start": "2026-03-01", "end": "2026-03-07"}` with `studio_channel_overview`.
- To compare channels, request the same report for each channel. Each result includes the profile name and channel ID.

Only the profiles specified at startup are available. The server checks the selected channel ID before each private report.
It does not remember a channel selection between requests.

**Optional thumbnail reports.** Enable the [YouTube Reporting API](https://console.cloud.google.com/apis/library/youtubereporting.googleapis.com)
to read existing daily reach reports. `studio_reach` returns `setup_required` if the channel has no active reach job.
Fieldbook cannot create or delete reporting jobs.

### Google Trends

`trends_explore_link` defaults to `gprop=youtube`. Use `images`, `news`, `froogle` or an empty string for other properties.
Use an empty term list for discovery. Compare terms on the same chart. A relative index cannot give a search count.

The [official Trends API](https://developers.google.com/search/apis/trends) has limited alpha access.
For chart values, [download a Trends CSV](https://support.google.com/trends/answer/4365538) and add
`--trends-file chart=/absolute/path/chart.csv` after `serve`. Restart the server after a file change.
Use only a selected Trends export. Each file can be up to 2 MB. The tool accepts the alias `chart`, never a file path.

## Tools

| Tool | Use |
| --- | --- |
| `fieldbook_status` | See available tools, missing setup, local request counts and the last reach check. |
| `youtube_search_videos` | Filter by dates, region, preferred language and order. Get public counts with the results. |
| `youtube_search_channels` | Find channels by topic. |
| `youtube_get_videos` | Read up to 100 IDs in batches of 50. Choose `full`, `summary` or `counts`. |
| `youtube_get_channels` | Resolve an @handle, a channel ID or a list of IDs. |
| `youtube_list_uploads` | Check a channel's uploads playlist without a search call. |
| `youtube_list_playlists` | List public playlists. |
| `youtube_list_playlist_videos` | Read public videos in a public playlist. |
| `youtube_sample_comments` | Sample top-level comments by time or relevance. |
| `youtube_list_replies` | Use the video ID and thread ID to check replies. |
| `studio_list_channels` | List enabled profiles and channel IDs without a Google request. |
| `studio_channel_overview` | Read totals or daily performance. |
| `studio_video_performance` | Check one video's performance over a date range. |
| `studio_content_types` | Compare formats reported by YouTube. |
| `studio_traffic_sources` | Find where views came from. |
| `studio_search_terms` | Get up to 25 search terms that led to views. |
| `studio_retention` | Inspect audience retention by video segment. |
| `studio_audience` | Read available age and gender percentages. |
| `studio_reach` | Read a day's thumbnail impressions and click-through rates. |
| `trends_explore_link` | Prepare a comparison by property, country, period and category. |
| `trends_read_export` | Read a page of rows from a selected Trends CSV. |
| `trends_now` | Read the public Google Search RSS feed by country. |

## Research checks

- Use dates in `YYYY-MM-DD` format. Public search uses UTC. Studio uses Pacific dates.
- A country filter selects available content. It cannot identify the viewers' locations. Language is a preference.
- Use `next_page` as `page_token` on the next call. For long descriptions, request `remaining_ids` separately.
- For growth, call `youtube_get_videos` in `counts` mode twice. Pass the first `snapshot` as `previous` on the second call.
  Keep the same IDs. The server does not save the first result. It accepts a previous reading up to 30 days old.
  Check both timestamps. A net change can include corrections. One reading gives no growth measurement.
- A comment sample can suggest a question. Check replies and the actual video before you claim it lacks an answer.
- The [default quota](https://developers.google.com/youtube/data/determine_quota_cost) includes 100 search calls per day.
  Each extra page uses another call. The status tool counts requests in this process only.

## Development

```sh
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv build
```

The test suite needs no Google credentials. It includes a local MCP session over standard input and output.
Use synthetic test data. Never attach private reports or credentials to issues.

[MIT license](LICENSE). This independent project uses the YouTube API Services. Google does not sponsor this project.
