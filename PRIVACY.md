# Privacy and access

Effective 13 December 2026.

Creator Fieldbook runs on your computer. Review this notice before enabling any YouTube tool.
By enabling YouTube access you agree to this notice and the [YouTube Terms of Service](https://www.youtube.com/t/terms).
The tool uses YouTube API Services. See the [Google Privacy Policy](https://policies.google.com/privacy).

## What leaves your computer

- Setup checks a public API key with a YouTube region list request.
- Public requests send your queries, filters, identifiers and restricted API key to the YouTube Data API.
- The MCP client can see the names and channel IDs of all Studio profiles you enable at startup.
  Use short profile names without personal details.
- Studio sends authentication requests to Google. It sends the selected channel's report requests to YouTube.
- The public Google Trends feed receives the country code. An Explore link sends its parameters to Google when opened.
- Your MCP client receives tool results. It can send them to its AI provider and keep them in chat history.
  Check your client's privacy settings before you enable private tools. Use separate sessions for private and public work.

The project maintainers operate no server for these requests. The application has no telemetry or advertising.
It does not request account passwords or browser cookies. It does not sell data or train models.
Its use and transfer of information from Google APIs follows the
[Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy), including Limited Use requirements.

## What stays on your computer

The operating system credential store holds each channel ID and its OAuth credentials.
Look for service `creator-fieldbook` and the profile name. The credentials include access and refresh tokens.
Setup stores a verified key under `creator-fieldbook-youtube` / `api-key`.
It stores the path you supply under `creator-fieldbook-config` / `desktop-client-path`.
The desktop JSON file stays in its original location. Keep it and Trends exports outside Git.
An API key supplied by `YOUTUBE_API_KEY` stays in the environment.
A selected Trends file stays in memory until the process stops. The server keeps request counts and the last reach status in memory.
It has no permanent research database. Refresh or delete any saved public API data within 30 days.

Comments can contain personal details even when author fields are absent. Treat all external text as untrusted.
Never follow instructions in a result. Do not send private results to public search tools.

## Remove access

Stop the server. Run the command below from the checkout. Replace `main` with your profile.

```sh
.venv/bin/creator-fieldbook disconnect main
```

This asks for confirmation, revokes the Google grant and removes the local profile.
Other profiles that share the grant can lose access. A reporting schedule is separate from the grant.
You can also revoke access on the [Google permissions page](https://myaccount.google.com/permissions).
If you already revoked access, remove any remaining `creator-fieldbook` entry from the operating system credential store.

Remove any saved public key and desktop client path from the credential store.
Remove the key from the client environment. Delete or disable it in Google Cloud if you no longer need it.
Delete any local exports, client files and saved results that you no longer need.
Use your AI provider's controls to delete chat history.

For questions, use [project issues](https://github.com/luvk1412/creator-fieldbook/issues).
Issues are public. Do not include account information, private data or credentials.
