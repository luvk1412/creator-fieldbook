# Creator Fieldbook

Research videos, find viewer questions and check your channel results from Codex or Claude Code.
Creator Fieldbook is a local [MCP](https://modelcontextprotocol.io/) server. All 21 MCP tools are read-only.
Enable only the groups you need.

| Group | What you can do | What you need |
| --- | --- | --- |
| Public YouTube | Search, check views, inspect uploads and read comments | A restricted YouTube Data API v3 key |
| Studio | Read performance, search terms, audience, retention and thumbnail results | Google desktop OAuth for your channel |
| Google Trends | Prepare a YouTube Search comparison, read a Trends export or check Google Search topics | No key |
| Status | Check enabled tools and request counts | No key |

**Current limits.** The Google Trends link opens a chart. It contains no measurements.
The public feed shows Google Search topics. Studio uses the official APIs directly.
The initial checks used simulated YouTube responses. Live channel access still needs verification.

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

### Public data

1. Enable [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com).
2. Create a key under [Credentials](https://console.cloud.google.com/apis/credentials).
   Restrict it to YouTube Data API v3. Apply an IP restriction if you have a fixed outbound address.
3. Supply `YOUTUBE_API_KEY` from a secret manager or the environment that starts the client.
   Keep the value out of the command line, chat, Git and MCP configuration.
4. Add `--youtube` after `serve`. For Codex, also forward the environment variable by name.

For example, use this entry in [Codex configuration](https://developers.openai.com/codex/mcp/).
Replace the executable path with the absolute path on your computer.

```toml
[mcp_servers.fieldbook]
command = "/absolute/path/creator-fieldbook/.venv/bin/creator-fieldbook"
args = ["serve", "--youtube"]
env_vars = ["YOUTUBE_API_KEY"]
```

For [Claude Code](https://code.claude.com/docs/en/mcp), start the client in the environment that contains the key.
Use the same command and arguments. Do not add the key to the registration command.

### Studio

1. Enable the Data API, [YouTube Analytics API](https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com)
   and [YouTube Reporting API](https://console.cloud.google.com/apis/library/youtubereporting.googleapis.com).
2. Configure [Google Auth Platform](https://console.cloud.google.com/auth/overview).
   If the app is in testing, add your own Google account as a test user.
   Create a **Desktop app** OAuth client. Save the downloaded JSON outside this repository.
3. Run the login command. Choose the correct channel in Google's sign-in page.
   Verify the displayed channel link before you save the profile.

```sh
.venv/bin/creator-fieldbook login main --client "$HOME/.config/fieldbook/client.json"
```

The two permissions are `youtube.readonly` and `yt-analytics.readonly`.
They allow nonfinancial reports. They do not authorize video edits or deletion.
Use macOS Keychain, Windows Credential Manager, Secret Service or KWallet.
If the grant expires, reconnect. See [privacy and access removal](PRIVACY.md).

Add `--profile main` after `serve`. No API key is necessary for Studio alone.
For a second channel, repeat login with another profile name. Use a separate server entry for each profile.
Each process checks the channel ID before every private report.

**Optional thumbnail reports.** The [Reporting API](https://developers.google.com/youtube/reporting/v1/reports)
prepares a daily file. Fieldbook reads this file in memory. You do not need to export it.
If `studio_reach` returns `setup_required`, review this separate local command.

```sh
.venv/bin/creator-fieldbook setup-reach main
```

It checks for an existing basic reach job. If none exists, it asks before it creates a daily schedule.
This changes the report schedule. No MCP tool can do this. The first report can take 48 hours.
The command does not change videos. Fieldbook has no job deletion command.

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
