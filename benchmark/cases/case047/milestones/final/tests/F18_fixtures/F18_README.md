# F18 historical inputs (owner: F18 / B author)

These are fixed test inputs, not outputs from the implementation being judged.
On 2026-11-12, `F18_generate.rs` was compiled and run once in the case's original
image, offline through casebox exec. The only storage dependency was the
independent published release 2.6.0, pinned in F18_Cargo.toml and F18_Cargo.lock.
The image's release archive SHA-256 was
`cef6a6d3a65ea334d6cdfb31fa2525c20184b7aa7bd1ad1e2e37502610d4609f`.
No candidate or reference dependency was used by the generator.
The historical package name in the provenance manifest identifies the upstream
release; callers and fixture filenames retain the neutral vocabulary.

The generation command inside that isolated image was:
`cargo run --offline --bin generate -- /generator` from a directory containing
these three source/manifest files. Output: `persistent savepoint id: 1`.
A reproduction must use an empty output directory, since create opens existing
files. The generator is an archival recipe only: tests never compile or run it,
and never require the historical crate in the neutral/judge image.
The historical-v3 input was regenerated in this review with the same pinned
release archive, after adding the composite table described below. The generator
checks all composite rows using that release before and after reopening and
requires its table statistics to report branch pages. The neutral product is
not used to create or verify these bytes. The original image lacked the archived
package; a scratch download matching the pinned SHA-256 supplied it only for
this isolated generation. The other two fixed inputs remain byte-for-byte unchanged.

- F18_historical-v3.velnora: format 3; u64 key 1 in each table. records contains
  "after", with persistent savepoint 1 retaining "before". Other tables contain
  integer i64 -37, float f64 2.5, bytes [0,7,255], empty unit (), optional
  Some(42u32), array [3u8,5,7], tuple (19u32,true), sequence vec![2u32,4,8].
  The additional composites table has keys 0..192 and values
  Vec<Option<&str>>, with a separate [&str; 2] text-arrays table; the model varies string lengths,
  preserves None versus Some(empty), crosses the one-byte length-prefix boundary,
  and spans branch and leaf pages. The same table is present in the saved state.
- F18_version-two.velnora: default historical format 2; records u64 key 5, value 91.
- F18_control-v3.velnora: explicit historical format 3; same u64 record 5 -> 91.
  The test reads this before deriving unknown-version inputs, using the
  historical header layout and xxh3 checksum rule.

F18_compatibility.py copies these inputs into writable temporary files before
opening them. The existing adjacent F18_legacy_v1.velnora remains unchanged
(a release 1.5.2 committed/closed database). No fixture is rewritten in place.
The five test identities and collection count are unchanged. The historical-record
node consumes historical-v3; the version-refusal node consumes version-two,
control-v3, and the existing v1 input.
This review restores historical savepoint restoration/deletion in the existing
records node; the preceding revision had removed those distinctions. The same
node now compares every composite row with its independent application model.

SHA-256 of fixed inputs:

- F18_historical-v3.velnora: `9aa36121b7b2ea5c8d9346567ecf528cee4f4449a007e237374864ab5320db8d`
- F18_version-two.velnora: `e2393a5b5602ee5cf8cf740cac03828c35d20bb0c4584bf93eae57928863b35c`
- F18_control-v3.velnora: `979a7cbf194ac8deb2258780322d6d7cd40cb4f21bfc0a1f9447fdbb06564f6e`

Ownership packaging: archival basenames carry F18_. To reproduce, copy
F18_Cargo.toml to Cargo.toml and F18_Cargo.lock to Cargo.lock in a fresh
writable recipe directory; copy F18_generate.rs beside them. The manifest
explicitly names that source. Run the command above there with an empty output
directory. These packaging names do not alter any input bytes.
