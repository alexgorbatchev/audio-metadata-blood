# audio-metadata-blood

Inspect local recordings, resolve recording metadata, and edit audio tags. The library is a Blood port of the MIT-licensed [audio-metadata crate in fetch-track-cli](https://github.com/alexgorbatchev/fetch-track-cli/tree/main/crates/audio-metadata).

## Install

Use Blood 0.0.28, FFmpeg and FFprobe 6 or newer, and curl 8.4 or newer. Add the dependency and its transitive capability grants to your package manifest, substitute the full commit you want to use, and run `blood pkg lock`.

```blood
deps: [
    Dep {
        name: "audio_metadata"
        source: .Git { url: "https://github.com/alexgorbatchev/audio-metadata-blood.git", rev: "<commit SHA>" }
        caps: [.Process, .Fs, .Env, .Clock, .Random]
    }
]
grants: [
    Grant { via: ["audio_metadata", "cli_deps"], source: .Git { url: "https://github.com/alexgorbatchev/cli-deps-blood.git" }, caps: [.Fs, .Env, .Process], allow_ffi: true },
    Grant { via: ["audio_metadata", "shazam"], source: .Git { url: "https://github.com/alexgorbatchev/shazam-blood.git" }, caps: [.Process, .Fs, .Env, .Clock, .Random] },
]
```

## Inspect and edit

```blood
let tools = audio_metadata.Tools {}
let token = audio_metadata.CancellationToken {}
let info = audio_metadata.inspect(tools, source, token)?
let json = info.json()
let destination = audio_metadata.write(tools, source, target, audio_metadata.TagUpdate {
    title: .Some("New title"),
}, token)?
```

- `inspect` reports the first audio stream, merged tags with container precedence, and attached artwork dimensions. `Inspection.json()` uses the same field names as the Rust crate, including `path`, `duration_seconds`, `bit_rate_kbps`, `sample_rate_hz`, `bpm`, `tags`, and the artwork fields.
- `write` edits MP3, AAC, FLAC, MP4 and M4A, Vorbis, Opus and Speex Ogg, WAV, and AIFF files. It tells the format by content, not by extension. `.None` leaves a tag alone, and `.Some("")` clears it. `apply` uses metadata and provenance to create a filename and comment, and `clean_output` publishes a byte-for-byte copy under a cleaned name. Both number occupied filenames.
- `square_art` accepts bounded JPEG, PNG, and WebP input and center-crops it to a 1400 × 1400 JPEG. `TagUpdate.artwork` and `apply` use this normalization by default. Set `prepared_artwork: true` on a `TagUpdate` to preserve the original JPEG or PNG bytes and dimensions. Prepared images must decode successfully and fit within 20 MiB, 16,000 pixels on either side, and 32 megapixels.
- New artwork replaces every attached picture, including legacy `COVERART` comments in Ogg files. Without new artwork, existing pictures are retained.
- `Tools.managed` checks for executables through `cli_deps` without installing them. `Tools` also accepts explicit paths for FFmpeg, FFprobe, and curl.

New targets are published with a no-clobber hard link from a private staging directory on the same filesystem. Pass the same path for both arguments to replace the source atomically. The directory must support hard links for newly named output. The caller owns source removal after a successful copy. Paths are UTF-8 strings. Publication is atomic for readers of the destination, with no power-loss durability guarantee.

Tags are written natively and match the Rust crate's layout. Only edited fields change: other ID3 frames, comments, atoms and chunks stay, and audio bytes are copied unchanged. ID3v2 tags are written as version 2.3 with UTF-16 text, and an ID3v1 block is merged into them. WAV files keep an INFO list, plus an ID3v2 tag when they have artwork or already had one. MP4 sample offsets are adjusted when the metadata grows. Compressed, encrypted and grouped ID3 frames keep their bytes, group identifier and header flags; an ID3v2.4 tag's flags move to their ID3v2.3 positions. A compressed ID3v2.4 frame is unpacked only when its ID or text encoding does not exist in ID3v2.3.

## Resolve metadata

Construct a `Resolver` with an application `user_agent`, optional `acoustid_client` application key, `Tools`, `Endpoints`, and `Cache`. An empty cache root disables disk operations, and an empty AcoustID key skips AcoustID in the fallback chain.

- `identify` tries Shazam and then AcoustID and applies the caller's acceptance predicate. `Recognition.incomplete` indicates a configured provider could not answer.
- `resolve(path, ResolveQuery { text, artist, title }, token)` enriches acoustic matches with iTunes and MusicBrainz. The last fallback uses the caller's artist and title. `Metadata.json()` preserves the Rust field names, including `release_date`, `cover_url`, `audio_source_url`, and the RFC 3339 `fetched_at`.
- `shazam`, `acoustid`, `itunes`, and `musicbrainz` can be called directly. `artwork` returns bounded image bytes. Pass `true` as the optional refresh argument to fetch fresh artwork and replace the cached bytes on success. Configure loopback endpoints to exercise the same code without contacting live providers.
- `Cache.get_json`, `Cache.put_json`, and `file_key` support caller-managed JSON entries and content identity. Resolver entries expire after seven days. Shazam, AcoustID, and artwork entries expire after thirty days. Missing, expired, or unreadable entries are cache misses. Entries use the Rust crate's layout, `<root>/<namespace>/<sha256 of key>.json` or `.bin`, so entries written by either are read by both. JSON entries have no size limit.

Identity comparison keys lowercase and trim text, canonically decompose it, remove Unicode marks, and recompose the remaining characters. This makes precomposed and decomposed spellings compare equally. Greek sigma uses the Unicode word-final lowercase form where appropriate. Punctuation and ligatures remain part of the comparison, and returned titles and artist names retain their original spelling.

Use `lowercase` when forming a query that should preserve accents, punctuation, and whitespace while applying Unicode lowercase mappings.

## Cancel active work

`CancellationToken { cancelled: true }` cancels at entry. For cancellation during a synchronous call, pass a caller-owned `std.tasks.CancelSource` as the final optional argument. The caller can cancel it from another task or thread and closes it after all users finish. A CLI can forward signals from its own signal watcher.

```blood
let cancel = std.tasks.CancelSource.new()
defer std.tasks.CancelSource.close(move cancel)
let token = audio_metadata.CancellationToken {}
let info = audio_metadata.inspect(tools, source, token, .Some(cancel))?
let image = resolver.artwork(url, token, true, .Some(cancel))?
```

`inspect`, `square_art`, `write`, `apply`, `clean_output`, and the resolver methods accept the same optional source. Active FFmpeg, FFprobe, and curl processes use an owned process group. Cancellation terminates the group and returns `Error.Cancelled`. Before publishing a staged audio file, the writer checks the atomic cancellation flag. If cancellation wins, it removes the staging directory and leaves the source and destination alone. If publication wins, it completes the filesystem operation and returns its result. A later cancellation leaves committed files in place.

## Develop

Install Blood 0.0.28, Clang, FFmpeg, FFprobe, curl, Python 3, and just. Run `just setup` and `just check`. The native tests generate audio and images locally and exercise metadata providers on an ephemeral loopback socket.

The checked-in identity tables use Unicode 18.0.0 and its [data license](UNICODE-LICENSE.txt). To regenerate them, download `UnicodeData.txt`, `DerivedNormalizationProps.txt`, and `DerivedCoreProperties.txt` from the [Unicode 18.0.0 database](https://www.unicode.org/Public/18.0.0/ucd/) into one directory, then run `uv run --no-project python scripts/generate_identity_unicode.py <ucd-directory> > identity_unicode_data.blood`.

## License

MIT. See [LICENSE](LICENSE).
