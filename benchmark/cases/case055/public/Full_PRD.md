# Git Repository Library Product Requirements

The product is a linkable library for applications that read, create, inspect, synchronize, and modify Git repositories.

### FP-01: Persistent and layered configuration

- Read Git configuration from individual files and combined configuration levels. Among loaded levels, application configuration overrides worktree configuration, which overrides repository, global, XDG, and system configuration in that order; a caller can query a selected level independently. Edits to a standalone combined configuration target its highest-priority writable level unless the caller selects a single writable level or a focused level.

- Retrieve and persist string, boolean, integer, and home-relative path values. Boolean conversion accepts case-insensitive true, yes, and on as true and false, no, and off as false; a variable without an assigned value is true, an empty value is false, and an integer accepted by signed 32-bit conversion is false exactly when it is zero. Other boolean values are refused as invalid values. Home-relative paths expand against the current user's home directory; requesting another user's home by name is refused as unsupported.

- Integer conversion accepts decimal, octal, and hexadecimal numbers and optional case-insensitive k, m, and g suffixes multiplying by 1,024, 1,048,576, and 1,073,741,824 respectively. Invalid numbers and values outside the requested signed 32-bit or 64-bit range are refused as invalid values.

- Enumerate configuration entries and all values of a multivalued variable, optionally restricted by a caller-supplied regular expression. Entry enumeration matches the expression against normalized keys; multivalue selection matches it against values. Replacing or deleting selected values preserves other values; when no value matches a multivalue replacement, the replacement is appended. Querying or deleting a missing variable reports not found, and replacing a multivalued variable through a single-value update is refused as ambiguous. Expressions support literals, character sets, repetition, alternation, grouping, and beginning and end anchors. Matching is case-sensitive and accepts a matching substring unless anchored; malformed expressions are refused as invalid patterns.

- Expand relative configuration includes relative to the including file, and make included assignments participate at the include's position so later assignments at that level win. An absent included file contributes no assignments and does not prevent reading the including file.

- A configuration snapshot retains the values present when it was obtained despite subsequent changes to the underlying configuration, and refuses writes as read-only.

- Configuration edits made under an exclusive edit session become visible to other readers when committed; abandoning the session discards those edits, and a competing writer is refused while the configuration remains locked.

- Configuration keys use Git 2.43.0 git-config's section, subsection, and variable grammar, except that refusal of digit-leading variable names is outside the supported grammar checks. Section and variable matching ignore case, while subsection matching preserves case. For a single-value query, the last assignment at the selected highest-priority level wins. Malformed section, key, or assignment structure and invalid escape sequences are refused as invalid configuration; malformed keys are refused as invalid names. Detection of unclosed value quotes is outside the supported content validation.

### FP-02: Repository creation and discovery

- Create a persistent bare repository or a repository with a working directory at a caller-selected location; reopening it preserves its repository identity and bare status.

- Initialization accepts a chosen initial branch. Without that choice, the configured initial branch is used, falling back to master when no initial branch is configured; the branch remains unborn until a commit is assigned to it.

- Open an existing repository from its repository directory or working directory, including a working directory that links to a separate repository directory. A location containing no repository is reported as not found, while an unsupported repository format is refused as unsupported.

- Discover the containing repository from a nested directory within a search area on the same filesystem. Discovery searches its starting directory even when that directory is a caller-specified ceiling. An ancestor ceiling and directories above it are excluded from the search. Discovery reports not found when no repository lies within the permitted search area.

- Report a repository's working-directory location, whether it is bare, whether HEAD has a commit, and whether its history is shallow. A bare repository has no working directory.

- Initialization can create missing parent directories when requested, copy caller-selected repository templates, or refuse an already initialized destination when reinitialization is prohibited. Failure to create a destination because its parent is not writable is reported as a filesystem failure.

- Repository configuration supports the repository-directory conditions, with case-sensitive or case-insensitive matching, and the current-branch condition documented in Git 2.43.0 git-config. Evaluate these against the supplied repository's repository-directory location and attached local branch name; detached HEAD does not match a branch condition. Only matching conditional includes contribute assignments. Edits through repository configuration target the repository level by default; callers can explicitly select a different single writable level or a focused level.

### FP-03: Path selection, attributes, ignores, and content conversion

- Match supplied paths individually or select paths from a working directory, index, tree, or difference list. Literal selection matches the named path and descendants of a named directory. Glob selection supports arbitrary-length and single-character wildcards, bracket character sets and ranges, and escaping; wildcards can match directory separators. An empty selection matches all paths. In an ordered selection containing positive and negative patterns, the first matching pattern decides inclusion or exclusion. Direct path, tree, and working-directory queries support explicit case-sensitive and case-insensitive matching; index selection follows the index's case mode by default and also supports explicit case-sensitive or case-insensitive overrides. Working-directory selection omits ignored untracked paths but retains tracked paths even when ignored, and is refused for bare repositories as lacking a working directory. Matching can return selected paths and identify patterns with no matches; an empty result succeeds unless the caller requests a not-found failure for no matches.

- Evaluate ignore rules for a repository-relative path even if the path does not exist or is already tracked. Git 2.43.0 gitignore pattern and negation rules govern matching against directory ignore files, repository-local exclusions, and the configured user exclusion file. Directory ignore files take precedence over repository-local exclusions, which take precedence over the user exclusion file; a rule in a deeper directory overrides a conflicting rule in an ancestor, and the last matching rule in one file wins. For negation, cross-source and deeper-directory overrides are supported for wildcard negations and for literal negations that follow a matching positive rule in the same file.

- Caller-added temporary ignore rules take precedence over persistent ignore sources and affect subsequent queries in the same repository. Clearing those rules restores evaluation from the persistent ignore sources rather than disabling those sources.

- Resolve attributes for a repository-relative path into the four distinct states set, unset, unspecified, and string-valued. Git 2.43.0 gitattributes pattern and assignment rules govern matching; repository-specific overrides take precedence over directory attributes, followed by configured user attributes and system attributes, with deeper directory rules and later assignments winning within their respective scopes.

- For paths explicitly selected as text, cleaning converts carriage-return-and-line-feed endings to line-feed endings, and export produces the selected line-feed or carriage-return-and-line-feed form. Paths explicitly marked binary bypass this conversion; applying no selected filters preserves the supplied bytes.

- The built-in identification filter supports Git 2.43.0 gitattributes identification conversion for content containing a single identification marker: exporting an associated blob through the selected filters expands its marker with that blob's identity, and importing content contracts its expanded marker. Applications can supply additional content filters whose selected transformations contribute to returned content; a filter's refusal causes conversion to fail.

- For text with no standalone carriage returns, when safe line-ending conversion is required and export with carriage-return-and-line-feed endings would not reproduce the supplied text's line endings, cleaning refuses the conversion as unsafe. An explicit allowance of unsafe conversion permits it.

- Attribute queries normally prefer a working-directory attribute file and fall back to the corresponding index file when it is absent. Callers can instead prefer the index file with working-directory fallback, or use only index attribute files.

### FP-04: Git object identity, storage, and packs

- Store and retrieve the four Git object kinds: blob, tree, commit, and annotated tag. Retrieval exposes the object's kind, content, and content length, and returns the original content independently of whether the object is stored loose or in a pack.

- Object identities use the Git 2.43.0 repository object format and SHA-1 or SHA-256 as defined by FIPS PUB 180-4, according to the repository's selected object format. The inputs are the object's kind, byte length, and exact uncompressed content in the order prescribed by Git's object format; the default repository object format is SHA-1. Computing an identity without storage returns the same identity as storing those inputs.

- Retrieve an object by its full identity or a unique identity prefix of at least four hexadecimal characters. An absent identity or an object of the wrong requested kind reports not found; a prefix matching multiple objects reports ambiguity, and a shorter prefix is refused as too short.

- Produce an unambiguous abbreviated identity for a stored object, starting at the configured abbreviation length or seven hexadecimal characters by default and extending until unique among stored objects. Full-identity output can be requested instead.

- Read objects from caller-added alternate object stores without directing new writes into those alternates. Object reads distinguish unavailable objects from content that cannot be decoded or fails object-integrity validation.

- Export caller-selected objects as a Git 2.43.0 pack and ingest a supplied Git 2.43.0 pack so that its objects can be retrieved by identity with their original content. A thin pack succeeds when its required base objects are available in the supplied destination database. Missing required bases and truncated or corrupt pack data are refused through a pack-ingestion failure.

- Applications can supply an object store that serves object lookups and receives new object writes through the public storage extension interface. Objects returned from that store retain their supplied content and kind through ordinary object access.

- Simultaneous reads and writes through an object database preserve the complete content and identity of every successfully stored object; a completed write is available to subsequent reads through that database.

### FP-05: File content and tree snapshots

- Create a blob from arbitrary supplied bytes or a readable file and retrieve its exact content and byte length, including empty content and content containing zero bytes. Importing a working-directory file applies that path's selected cleaning filters; importing raw bytes preserves those bytes.

- Create a tree from named child entries or modify a supplied tree by inserting, replacing, or removing children. Written trees preserve child names, referenced identities, and the distinction between regular files, executable files, symbolic links, subtrees, and submodule commits; previously written trees retain their contents.

- By default, tree creation refuses entries whose referenced object is absent or has a kind incompatible with the entry's file mode, except that a submodule commit need not exist in the containing repository. An all-zero identity is refused as invalid. Empty child names, names containing a directory separator, and names designating the current directory, parent directory, or Git repository metadata directory are refused as invalid names.

- Enumerate a tree's children, retrieve a child by name or relative descendant path, and visit nested tree entries with their relative paths. A nonexistent descendant reports not found; traversal supports both parent-before-children and children-before-parent observations, and a caller can stop traversal or omit a selected subtree in parent-before-children traversal.

- Resolve an object to a requested underlying kind by following annotated-tag targets and the commit-to-tree relationship. A relationship that cannot reach the requested kind is refused as an invalid conversion.

### FP-06: Commit recording and amendment

- Create a standalone commit from a supplied tree, an ordered list of parent commits, author and committer identities with timestamps and timezone offsets, and a message with optional encoding information. Reading it returns that tree, the parents in their supplied order, both identities, the raw message, and the supplied encoding information; zero parents creates a root commit and multiple parents record a merge commit.

- Amend a commit by replacing selected author, committer, message, encoding, or tree information. The amended commit retains the original parents and unselected identities, encoding, and tree, uses the original message with leading newline characters removed when no replacement message is supplied, and leaves the original commit readable.

- Retrieve a commit's selected parent or first-parent ancestor by generation. Requesting a parent or ancestor beyond the available history reports not found.

- Accept caller-provided commit signatures and additional commit headers, preserve them in the stored commit, and recover a selected signature together with the unsigned commit content. When requesting a signature from the caller, provide the complete unsigned commit content, including its additional headers and message. Asking for a signature absent from the commit reports not found.

- For messages with paragraphs separated by empty lines, expose a one-line summary of the first paragraph and a body comprising the remaining paragraphs with surrounding whitespace trimmed; a message with no nonempty remainder has no body. Explicit message cleanup removes leading and trailing blank lines, reduces runs of interior blank lines to one, removes trailing whitespace from each line, optionally removes lines starting with the selected comment character, and terminates nonempty cleaned content with a newline. Raw commit creation does not perform that cleanup automatically.

### FP-07: References, branches, and reference history

- Persist direct references to object identities and symbolic references to other reference names. Read both individually stored and packed references, resolve a symbolic reference to its final direct target, enumerate references, and retrieve one by name; a missing target reports not found. Namespaced references without redundant path separators follow the reference-name restrictions documented by Git 2.43.0 git-check-ref-format; top-level pseudoreference names instead contain only uppercase letters and underscores and begin and end with a letter. Names violating these restrictions are refused as malformed.

- Create, update, rename, and delete references. Creation or renaming over an existing reference is refused as already existing unless replacement is requested; conditional updates and conditional deletion are refused as concurrently modified when the stored target differs from the caller's expected target.

- Create and enumerate local and remote-tracking branches, point a local branch at a commit, rename it, and remove it. Deleting the current branch is refused as in use; upstream association requires an existing local or remote-tracking branch, and missing upstream information reports not found. Callers can remove an upstream association.

- Set the repository's current branch or detach HEAD at a commit, and distinguish attached, detached, and unborn HEAD. Changing HEAD alone leaves working-directory content unchanged.

- Extending standalone commit recording, a caller can create a commit and advance a selected reference to it. An existing reference must point at the new commit's first parent; otherwise advancement is refused as a changed tip. Amending while updating a reference requires that reference to point to the commit being amended.

- Read and persist reflogs with each entry's old identity, new identity, actor, time, and description; expose entries newest first. When repository reflog recording is enabled, explicitly enabling a reference's reflog makes subsequent updates append history. Ordinary reference updates use the configured user name and email as the actor when those values are supplied. Removing a selected entry can reconnect the adjacent history when requested. Boolean-enabled recording creates histories by default for the current-checkout reference, local and remote-tracking branches, and notes references; other references need explicit history enablement.

- An exclusive reference-edit session accepts target changes and deletions only for references the session has locked. A successful commit makes all requested changes persistent, and abandoning an uncommitted session discards them; a competing edit of a locked reference is refused as locked. A failed commit may leave some requested changes applied.

### FP-08: Tags and object notes

- Create a lightweight tag pointing directly at an object, or an annotated tag retaining its target identity and kind, tag name, tagger, and message. Retrieve those annotation values, list tags with optional name-pattern selection, and remove a tag name without removing its target object.

- Tag names must satisfy the supported namespaced reference-name restrictions and must not begin with a hyphen. Tag creation refuses a name violating those restrictions as malformed, and refuses an existing name unless replacement is requested. Deleting or looking up a missing tag reports not found, and resolving nested annotated tags returns the final non-tag target.

- Attach a textual note with author and committer identities to an object in a selected notes namespace, retrieve it, enumerate associations between annotated objects and notes, and remove a note while leaving the annotated object unchanged. Creating an already present note is refused unless replacement is requested; a missing note reports not found.

- Reading or editing notes from a supplied notes commit supports a detached notes history without advancing a notes reference. A newly written notes commit retains the other note associations from its supplied predecessor.

### FP-09: Revision resolution and history queries

- Resolve the supported Git 2.43.0 gitrevisions expressions naming full or abbreviated identities, references, numbered parents and first-parent ancestors, peeled tag targets, tree paths, and numbered reflog positions. Given an expression and the repository's objects, references, and reflogs, return the object it denotes; when the expression names a branch or HEAD, also expose the associated reference. Resolve both endpoints of ordinary exclusion ranges and symmetric-difference ranges and distinguish those two range meanings. Malformed expressions are refused as invalid revisions, absent results report not found, and ambiguous object prefixes report ambiguity.

- Walk commits reachable from selected starting commits while excluding specified commits and their ancestors, with each included commit delivered once. Walking can be restricted to first-parent ancestry or commits affecting selected paths; reaching the end is distinguishable from a traversal failure. A merge affects selected paths for traversal exactly when the selected paths differ from those of every parent.

- Revision walking offers ordering by commit time from newest to oldest, topological ordering in which children precede their parents, and reversal of the selected ordering. When time ordering is combined with topological ordering, the child-before-parent constraint takes precedence.

- Determine whether one commit is a strict descendant of another, whether a commit is reachable from any supplied tip, and the numbers of commits reachable exclusively from each of two tips. A commit is not its own strict descendant but is reachable from itself.

- Find the best common ancestors of two commits: common ancestors that are not ancestors of another common ancestor. Unrelated histories report that no merge base exists; callers can retrieve all best common ancestors when more than one exists.

- Describe a commit using Git 2.43.0 git-describe's documented tag-selection and commit-distance rules, given the target commit and available repository references. Defaults use the tag-selection results of Git 2.43.0 git-describe with its documented ten-candidate default, consider annotated tags, and a minimum of seven hexadecimal characters for the commit abbreviation; callers can select all tags or all references, restrict eligible names, follow only first parents, or request an identity fallback when no eligible name exists. That fallback is an unambiguous abbreviation respecting the selected minimum length. Without fallback, absence of an eligible name reports not found.

### FP-10: Staging and conflict records

- Read and persist a repository's index, or edit a separate index, preserving paths, content identities, file modes, and conflict stages. An index created without disk backing supports index edits but refuses attempts to persist it as lacking disk backing; iteration returns entries ordered by path.

- Stage individual working-directory files or supplied content, replacing the prior staged version of that path, and remove selected entries. Pattern-based staging skips ignored untracked files unless forced but updates already tracked files even when ignored; staging an explicit individual file bypasses ignore exclusion. A missing or unreadable source file fails as a filesystem failure.

- Bulk updating selected tracked index entries refreshes their staged content from existing working-directory files and removes entries whose files were deleted, without adding untracked files. Caller selection can omit individual matching paths or stop the bulk operation.

- Replace index contents from a tree and write a conflict-free index as a tree preserving its staged content and modes. An index containing unresolved conflicts is refused as unmerged when a tree is requested.

- Add, retrieve, enumerate, and remove per-path conflict records that separately preserve common-ancestor, ours, and theirs entries, allowing a side to be absent. Replacing a conflicted path by a staged working-directory file removes that path's unresolved conflict.

- Commit staged changes with the supplied message preserved, using the current HEAD as first parent, or create a root commit for unborn HEAD, and advance HEAD or its attached branch. The caller can supply author and committer identities; an omitted identity uses the configured user identity and current time, and absent required user identity configuration is refused as missing identity information. By default, a staged snapshot identical to the parent snapshot, or an empty staged snapshot for unborn HEAD, is refused as unchanged; explicit permission permits an empty commit. Unresolved conflicts prevent committing as unmerged.

### FP-11: Diffs, patches, and patch application

- Compare trees, an index and a tree, a working directory and an index, a working directory and a tree, blobs, or supplied byte content. Expose additions, deletions, content modifications, and file-mode changes with old and new paths and content identities; reversing the comparison reverses additions and deletions. A working-directory comparison includes tracked modifications by default, and includes ignored or untracked paths only when requested.

- Text differences expose changed and context lines grouped into hunks with their old and new line positions, and counts of inserted and deleted lines. Callers control the number of surrounding context lines and the number of intervening unchanged lines allowed between combined hunks; defaults are three context lines on each side and zero additional interhunk lines. Within each contiguous changed region of a hunk, deleted lines precede added lines.

- Restrict comparisons by selected paths, include or exclude ignored and untracked files, and suppress differences consisting only of all whitespace, changes in whitespace amount, or end-of-line whitespace according to the selected whitespace mode. In repository comparisons, an unset diff attribute designates binary content and suppresses textual hunks. Explicitly forcing text enables text comparison of binary-designated content, while forcing binary suppresses textual hunks.

- Requested rename and copy detection associates a removed source with an added destination of identical content as a rename, or a retained source included among copy candidates with an identical added destination as a copy. Identical content has similarity one hundred percent. When the caller supplies a similarity measure, a score at least the selected percentage threshold qualifies; the default threshold is fifty percent for both renames and copies. Renamed or copied files retain any remaining content differences in their patches. A selected rename or copy threshold of zero requests its default.

- Export differences as patches and parse supplied Git patches into inspectable differences. Text patches retain enough information to reproduce the described changes, and binary patches requested with binary content retain enough information to reproduce binary changes. Malformed patch data is refused as invalid data.

- Apply a patch to a working directory, an index, both, or a supplied tree with the result returned as an index. Only the selected destination changes; applying to both requires matching preimage content in the working directory and index. A hunk whose required preimage does not match is refused as not applicable, and a check-only request reports applicability without changing the destination.

- Application selection can omit individual files or hunks, and caller cancellation stops application with a cancellation failure. Patch inspection distinguishes out-of-range hunk or line requests from existing hunks and lines.

- Generate a non-merge commit's changes as an email patch retaining its author, date, message, and applicable change content, with caller-selected patch numbering. A merge commit is refused as an unsupported email-patch source.

### FP-12: Working-directory checkout, status, and reset

- Checkout a commit, tree, or index to materialize selected paths with their content, executable status, and symbolic-link targets, applying selected export filters unless filtering is disabled. Checkout updates the index when enabled and leaves HEAD selection to the caller.

- Safe checkout is the default: changes that would overwrite conflicting uncommitted tracked content or nonignored untracked content are refused as checkout conflicts, while nonconflicting local changes remain intact. Forced checkout permits overwriting tracked content with the requested snapshot; a dry run leaves both index and working directory unchanged.

- Checkout can recreate missing files, restrict checkout to content updates of existing files without creating files, deleting files, or applying file-type changes, select ours or theirs for unresolved paths, and explicitly remove untracked or ignored files. Ignored files occupying a target path may be overwritten by default; requesting protection for ignored files instead reports a checkout conflict. Selecting a conflict side for checkout leaves its staging conflict records unresolved.

- Status distinguishes staged changes relative to HEAD from unstaged changes relative to the index, with additions, deletions, modifications, type changes, unresolved conflicts, untracked paths, and ignored paths distinguishable. Unresolved paths remain reported when either comparison is selected. Callers can select either comparison or both, restrict paths, include unchanged files, and request rename detection over the complete set of paths. The default status selection includes untracked and ignored paths.

- Single-path status reports not found when a path is absent from HEAD, index, and working directory, and reports ambiguity when the requested path matches multiple entries. Working-directory status and checkout are refused as lacking a working directory for a bare repository.

- Soft reset moves HEAD to the selected commit; mixed reset additionally replaces the index with that commit's tree; hard reset additionally replaces tracked working-directory content. Hard reset leaves unrelated untracked and ignored files intact.

- A path-restricted reset replaces only matching index entries from a selected commit, leaving HEAD and working-directory content unchanged. Without a target commit, it removes the matching index entries.

### FP-13: Merging content and histories

- Analyze a proposed merge against a current commit or unborn branch. The result distinguishes a target that already contains the proposed history, a target that is a strict ancestor of the proposed tip and can fast-forward, unrelated or diverged histories requiring a merge, and an unborn target. An unborn target is also eligible for fast-forward; a possible fast-forward also permits an ordinary merge. Expose the configured preference for ordinary merging, prohibiting fast-forward, or allowing fast-forward only. The preference values true, false, and only select these three choices respectively.

- Merge supplied ours and theirs file contents against a supplied common ancestor. Changes confined to nonoverlapping regions are retained from both sides; incompatible edits to the same region produce a distinguishable unresolved result containing both alternatives.

- Merge two trees or commits to produce an index with resolved content for compatible paths and separate ancestor, ours, and theirs entries for unresolved paths. With rename handling enabled, a file renamed on one side and modified on the other retains the modification under its new name when the changes do not conflict.

- Conflict policies are normal unresolved conflict, favor ours, favor theirs, and union; normal unresolved conflict is the default. Favoring a side chooses that side only for conflicting text regions while retaining compatible edits; union retains both sides' conflicting text without conflict markers. An explicit fail-on-conflict request takes precedence over returning an unresolved index and refuses the merge as conflicting when unresolved entries remain.

- A repository merge writes its result to the index and working directory and records merging state for later completion, leaving commit creation to the caller. Unresolved paths remain identifiable in the index. Completing the merge with a staged commit without otherwise changing HEAD uses the original current commit as first parent and the recorded incoming heads as additional parents in their supplied order. Explicit state cleanup clears the recorded merge state.

- A repository merge refuses staged changes that differ from the merge result at those staged paths, and refuses tracked or nonignored untracked working-directory changes at paths the merge would change, as uncommitted-change conflicts. Staged changes already identical to the merge result are accepted. Unstaged modifications to paths the merge leaves unchanged remain intact.

### FP-14: Cherry-pick, revert, and rebase

- Cherry-pick applies a commit's change from its parent to a selected current commit, and revert applies the inverse of that change, producing an index result or updating a repository's index and working directory. A root commit's change is measured against an empty tree. Applying a merge commit requires a valid selected mainline parent, against which its change is measured; missing or out-of-range mainline selection is refused as invalid. A mainline selection for a non-merge commit is refused as invalid. Conflicting replay retains separate conflict entries rather than creating a completion commit; repository operations record cherry-picking or reverting state for the caller to complete or clear.

- Begin a rebase from a selected branch and upstream onto a selected target. Replay the non-merge commits reachable from the branch but not from the upstream, in their original ancestry order for a linear history; merge commits are omitted. If no target is supplied, use the upstream; if no upstream is supplied, use the target as the exclusion boundary. Expose the selected operations and advance through their changes. Applied operations expose their resulting index and unresolved conflicts; committing an unresolved operation is refused as unmerged. A working-directory rebase refuses preexisting staged or tracked working-directory modifications as uncommitted changes.

- Commit a resolved rebase operation with the supplied committer, retaining the original author and message unless replacements are supplied. Each created replay commit has exactly one parent: the selected rebase target for the first created result, then the preceding created result. An operation whose resulting tree equals its new parent's tree reports already applied rather than creating a duplicate commit and leaves the replay tip unchanged.

- A rebase in a working directory can be reopened after closing its handle and continued from its recorded operation. Finishing advances the rebased branch to the replayed history and clears rebasing state; aborting restores the original HEAD and its committed snapshot in the index and tracked working directory.

- An explicitly requested isolated rebase returns editable operation results and creates replayed commits without changing the repository's HEAD, index, working directory, or recorded rebase state.

### FP-15: Stashing local changes

- Save tracked staged and unstaged modifications as a named stash entry and restore the tracked index and working directory to HEAD. By default untracked and ignored files are excluded; callers can include untracked files or include both untracked and ignored files, which removes the included files from the working directory after saving. Keeping staged changes retains their staged snapshot in the index and working directory. Retaining all original modifications instead preserves both index and working directory after saving and takes precedence over cleaning. A repository without an initial commit is refused as unborn, and a bare repository is refused as lacking a working directory.

- Enumerate saved stashes newest first with their descriptions and identities, and remove a selected stash. Saving with no selected local changes reports unchanged; a nonexistent stash selection reports not found.

- Apply a stash's saved content to the working directory without removing the stash, with optional reinstatement of the saved staged state. Popping removes the stash only when application succeeds.

- When restoring tracked changes would overwrite incompatible local modifications, stash application is refused as conflicting and leaves the tracked index and files unchanged. Untracked or ignored files restored by that application may remain even if the tracked changes cannot be applied; a conflict while reinstating the saved index leaves both the index and working directory unchanged.

### FP-16: Line attribution and canonical identities

- Blame a tracked text file at a selected commit and attribute each requested line to the commit that last changed it, retaining that commit's author and committer, the original path and line position, and whether attribution reached the selected history boundary. Without explicit bounds, attribution covers the entire file through its history from HEAD.

- Limit attribution by inclusive line bounds, an oldest and newest commit, or first-parent history; optionally ignore whitespace-only changes. A file absent from the selected commit reports not found.

- Attribute supplied modified file content relative to an existing blame result, preserving attribution for unchanged lines and distinguishing newly changed lines as uncommitted.

- Resolve supplied names and email addresses through a mailmap. Each mapping selects an exact email address, optionally restricted to an exact name, and replaces the name, email address, or both; unprovided replacement components retain their original values. A matching name-specific mapping takes precedence over an email-only mapping, and later definitions of the same email-and-optional-name mapping replace earlier definitions. Unmapped identities remain unchanged. Repository mailmaps combine working-directory mappings, configured blob mappings, and configured file mappings in that order; bare repositories use HEAD's mailmap as the default blob source.

- Applying a mailmap to commit identities or blame results changes the returned author and committer identity information while preserving the stored commits and their identities.

### FP-17: Remote synchronization and cloning

- Create, inspect, enumerate, rename, and delete persisted remotes with fetch and push locations and reference mappings, or use a temporary remote without persisting it. The default fetch mapping for a newly created named remote is a forced wildcard mapping from all source branches into that remote's tracking namespace. Renaming updates its remote-tracking branches and configuration, while deleting removes them; malformed names and replacement of an existing remote name are refused.

- Parse fetch and push refspecs, match source and destination names, and translate between them, preserving wildcard substitution and the requested force-update policy. A named source maps to its selected destination; paired wildcards substitute the same matched name portion in either direction. A fetch mapping without a destination downloads history without creating a local reference from that mapping; separately configured mappings can still update their matching tracking references. A push mapping without a source deletes its destination. Mismatched wildcard mappings and malformed destination reference names are refused as malformed; translation of a nonmatching name is refused as not matching.

- Connect to repositories through local filesystem locations, the native Git protocol, or smart HTTP servers whose responses declare their body lengths or use chunked transfer, and expose their advertised references and object format. Resolve a reported symbolic default branch to its branch name; if only a HEAD identity is available, prefer the configured initial branch among branches with that identity, otherwise use the first matching advertised branch. Missing HEAD or absence of a matching branch reports no default branch.

- Fetch selected remote references and the objects needed to read their histories, making the downloaded objects available locally and updating the selected tracking references. A fetch uses configured mappings when none are supplied, follows tags pointing into the downloaded history by default, and supports explicitly following all tags or only tags selected by refspecs. Explicit pruning removes tracking references whose remote sources disappeared.

- Native Git and smart HTTP fetches can request a positive total history depth according to Git 2.43.0 git-fetch's depth option, measured from each selected remote tip with the tip counted as the first commit. A later fetch can obtain a greater total depth or remove the shallow boundary by obtaining the remaining history. The destination exposes the resulting shallow or complete-history status; full history is the default for a new unrestricted fetch.

- Push selected reference creations, changes, and deletions with the required objects to a receiving repository, distinguishing accepted updates from individual rejections. A non-fast-forward branch update is refused unless forced; local filesystem pushes to a non-bare repository are refused as an unsupported destination.

- Clone a source repository into a new bare repository or a repository with a working directory, retaining fetched objects and configuring its remote. A working-directory clone creates and attaches HEAD to the selected branch or the source's default branch, associates that branch with its remote upstream, and checks out its content unless checkout is disabled. An unrestricted full-history clone fetches all source tags. A nonempty destination is refused as already occupied and a requested nonexistent branch reports not found.

- Transfer notifications expose received object and byte counts and reference changes. For a completed smart HTTP fetch, the received-byte count is at least the byte length of the serialized received pack and at most the combined upload-pack response body lengths for that fetch, including protocol framing and progress data; HTTP headers and HTTP transfer framing are excluded from this upper bound. Caller cancellation of a transfer returns a cancellation failure rather than successful completion; an inaccessible source or a failed connection reports an access or connection failure.

### FP-18: Fetching from Git bundles

- Extend remote synchronization to readable local Git bundle files, recognizing a bundle from its contents independently of its filename extension. Accept Git 2.43.0 bundle-format versions two and three, exposing the declared SHA-1 or SHA-256 object format; a bundle without an explicit object-format declaration uses SHA-1.

- Advertise exactly the references recorded in a bundle with their identities, placing a recorded HEAD first. A bundle supplies no symbolic-reference targets and does not synthesize HEAD when none was recorded; its advertised references remain readable after disconnection.

- Fetch a self-contained bundle or an incremental bundle whose prerequisite objects are present locally into a repository with the matching object format. If at least one selected tip is absent locally, make all the bundle's packed objects available locally, including packed objects outside the selected reference histories, while updating only the references selected by the fetch mappings.

- If at least one selected tip is absent locally, a missing prerequisite refuses the fetch and identifies a missing object, and a truncated or invalid pack refuses the fetch without advancing destination references. When all selected tips are already present locally, missing prerequisites or damage to the unused bundle pack do not prevent a successful fetch.

- Refuse a bundle with a different object format from the destination as incompatible. Refuse depth-limited fetches, unshallow requests, and fetching into an already shallow repository as unsupported, preserving its existing shallow boundary and destination references.

- Refuse bundle push, filtered bundles, and unknown bundle capabilities as unsupported. A malformed header or an ordinary file that is not a bundle is refused as an unsupported remote source, while failure to read a source that exists is reported as a filesystem failure rather than a format mismatch.

- Cancellation through transfer progress or an explicit stop request fails the bundle fetch without advancing selected references. A subsequent fetch using the same remote can succeed once cancellation is withdrawn.

### FP-19: Submodule management

- Discover and enumerate tracked submodules. Lookup by recorded name exposes their location, URL, configured branch, and commit identities from HEAD, the index, and the checked-out subrepository. Lookup by tracked path exposes the path and those commit identities; declaration metadata is guaranteed through lookup by recorded name. An unregistered nested Git repository is distinguishable from an absent submodule; the former reports an existing unregistered repository and the latter reports not found.

- Set up a submodule from a chosen path and URL, clone its repository, and finalize it by staging its declaration and current submodule commit in the containing repository. An existing conflicting index path is refused as already occupied.

- Initialize local submodule configuration from its recorded declaration, resolve relative URLs against the containing repository's default remote location, and synchronize a changed submodule URL into the checked-out subrepository. Prefer the remote supplying the current branch's existing upstream, otherwise use the conventional primary remote. In an ordinary working-directory repository without either remote, use that working-directory location. Relative parent components move upward through the chosen location before appending the submodule path. Opening a submodule requires an initialized subrepository and otherwise reports not found.

- Update a submodule to the commit recorded in the containing index, cloning an uninitialized subrepository into its existing empty directory when initialization is requested. Fetch a missing target commit when fetching is enabled, and refuse the update as missing a target when that commit is unavailable and fetching is prohibited.

- Submodule status distinguishes presence in HEAD, index, declarations, and working directory, changes of the recorded commit, and dirty subrepository content. The four ignore choices are none, untracked files, dirty content, and all: they respectively report all changes, omit untracked dirtiness, omit content dirtiness while retaining commit movement, or omit change details while retaining presence information.

### FP-20: Linked working trees

- Add a named linked working tree at a chosen destination, selecting an existing branch or creating a branch with the new tree's name from the current commit when no branch is supplied, and materialize its selected commit. Open it as a repository, enumerate linked working trees, and retrieve their names and working-directory locations; missing names report not found and duplicate names or occupied destinations are refused as already existing.

- Linked working trees share stored objects and ordinary branch references while retaining separate HEAD selections, indexes, working-directory changes, and HEAD reflogs. An operation through one working tree observes shared reference changes without replacing another working tree's local staged content.

- Creating a linked working tree refuses a branch already checked out by another working tree as in use. Switching from one attached local branch to a different local branch likewise refuses a branch checked out by another working tree, and branch deletion refuses branches checked out in any linked working tree. Renaming a checked-out branch updates the affected working tree's HEAD association.

- Lock and unlock a linked working tree, preserving an optional lock reason and exposing its lock status. Each tree retains its own lock and reason independently of the other linked working trees. Pruning ordinarily refuses a locked tree or a tree with a valid working-directory link; explicit overrides permit pruning either condition, and removal of a checked-out directory requires an explicit request.

- Validate the existence of a linked working tree's working directory and associated repository metadata directories, and identify a missing directory as invalid. Pruning an eligible tree removes its linked-repository registration so it no longer appears in the linked working-tree list.
