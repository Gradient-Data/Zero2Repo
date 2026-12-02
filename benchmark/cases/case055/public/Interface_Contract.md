# Interface Contract

The product is the C library libnex2, installed from its source root with CMake. C callers include `<nex2.h>`. The installed umbrella header is `include/nex2.h`; extension declarations used by callers are available as `<nex2/sys/filter.h>` and `<nex2/sys/odb_backend.h>`.

The installation supports this command form, with caller-selected paths and job count:

```text
cmake -S <source> -B <build> -DBUILD_TESTS=OFF -DBUILD_CLI=OFF -DBUILD_EXAMPLES=OFF -DBUILD_SHARED_LIBS=ON -DUSE_THREADS=ON -DUSE_HTTP=ON -DCMAKE_BUILD_TYPE=Debug -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_INSTALL_PREFIX=<prefix> -DCMAKE_C_COMPILER=<compiler>
cmake --build <build> --parallel <jobs>
cmake --install <build>
```

`CMAKE_C_COMPILER_ARG1` accepts additional compiler arguments. Installation supplies the headers and a linkable shared library under the selected prefix. `pkg-config --cflags --libs libnex2` supplies compile and link arguments. `PKG_CONFIG_PATH` and `PKG_CONFIG_LIBDIR` select metadata search locations, and `LD_LIBRARY_PATH` selects runtime library search locations.

Applications bracket use with `git_libnex2_init` and `git_libnex2_shutdown`. Results are C return values, output parameters, callback arguments and repository files. Integer operation status uses zero for successful completion and a negative value for failure; predicate and count returns are identified on their entries. Error information is obtained through `git_error_last`. Diagnostic wording is not fixed.

`const char *` text results are NUL-terminated strings. Byte results use a pointer with an explicit byte count. `git_buf.ptr` and `git_buf.size` expose that pair. Pointer-array results carry a count. Caller context pointers are passed back to callbacks. Repository-relative path arguments use `/` as the directory separator. Configuration text and pathname inputs can be supplied as UTF-8; object and file content is exchanged as bytes.

CMake configuration, build and install commands exit 0 on completion and nonzero on failure.

## `git_apply_location_t`

Public C enum type `git_apply_location_t`.

Encodings: `GIT_APPLY_LOCATION_WORKDIR`, `GIT_APPLY_LOCATION_INDEX = 1`, `GIT_APPLY_LOCATION_BOTH = 2`.

## `git_attr_value_t`

Public C enum type `git_attr_value_t`.

Encodings: `GIT_ATTR_VALUE_UNSPECIFIED = 0`, `GIT_ATTR_VALUE_TRUE = 1`, `GIT_ATTR_VALUE_FALSE = 2`, `GIT_ATTR_VALUE_STRING = 3`.

## `git_branch_t`

Public C enum type `git_branch_t`.

Encodings: `GIT_BRANCH_LOCAL`, `GIT_BRANCH_REMOTE = 2`, `GIT_BRANCH_ALL`.

## `git_config_level_t`

Public C enum type `git_config_level_t`.

Encodings: `GIT_CONFIG_LEVEL_SYSTEM`, `GIT_CONFIG_LEVEL_XDG`, `GIT_CONFIG_LEVEL_GLOBAL`, `GIT_CONFIG_LEVEL_LOCAL`, `GIT_CONFIG_LEVEL_WORKTREE`, `GIT_CONFIG_LEVEL_APP`.

## `git_delta_t`

Public C enum type `git_delta_t`.

Encodings: `GIT_DELTA_UNMODIFIED = 0`, `GIT_DELTA_ADDED = 1`, `GIT_DELTA_DELETED = 2`, `GIT_DELTA_MODIFIED = 3`, `GIT_DELTA_RENAMED`, `GIT_DELTA_COPIED`, `GIT_DELTA_IGNORED = 6`, `GIT_DELTA_UNTRACKED = 7`, `GIT_DELTA_TYPECHANGE = 8`, `GIT_DELTA_CONFLICTED = 10`.

## `git_diff_flag_t`

Public C enum type `git_diff_flag_t`.

Encodings: `GIT_DIFF_FLAG_BINARY = 1`.

Flags combine with bitwise OR.

## `git_diff_line_t`

Public C enum type `git_diff_line_t`.

Encodings: `GIT_DIFF_LINE_CONTEXT = 32`, `GIT_DIFF_LINE_ADDITION = 43`, `GIT_DIFF_LINE_DELETION = 45`.

## `git_direction`

Public C enum type `git_direction`.

Encodings: `GIT_DIRECTION_FETCH`, `GIT_DIRECTION_PUSH`.

## `git_error_code`

Public C enum type `git_error_code`.

Encodings: `GIT_OK = 0`, `GIT_ERROR = -1`, `GIT_ENOTFOUND`, `GIT_EEXISTS = -4`, `GIT_EAMBIGUOUS = -5`, `GIT_EUSER`, `GIT_EBAREREPO = -8`, `GIT_EUNBORNBRANCH = -9`, `GIT_EUNMERGED = -10`, `GIT_ENONFASTFORWARD = -11`, `GIT_EINVALIDSPEC = -12`, `GIT_ECONFLICT = -13`, `GIT_ELOCKED = -14`, `GIT_EMODIFIED = -15`, `GIT_EAPPLIED = -18`, `GIT_EPEEL = -19`, `GIT_EMERGECONFLICT = -24`, `GIT_ITEROVER`, `GIT_EAPPLYFAIL = -35`, `GIT_EUNCHANGED = -38`, `GIT_ENOTSUPPORTED = -39`.

| Status | Meaning |
| --- | --- |
| `GIT_OK` | successful completion. |
| `GIT_ERROR` | generic failure. |
| `GIT_ENOTFOUND` | not found. |
| `GIT_EEXISTS` | already exists. |
| `GIT_EAMBIGUOUS` | ambiguous result. |
| `GIT_EUSER` | caller cancellation. |
| `GIT_EBAREREPO` | working directory required. |
| `GIT_EUNBORNBRANCH` | unborn branch. |
| `GIT_EUNMERGED` | unmerged result. |
| `GIT_ENONFASTFORWARD` | non-fast-forward update. |
| `GIT_EINVALIDSPEC` | invalid name or specification. |
| `GIT_ECONFLICT` | checkout or uncommitted-change conflict. |
| `GIT_ELOCKED` | locked resource. |
| `GIT_EMODIFIED` | concurrently modified target. |
| `GIT_EAPPLIED` | already applied. |
| `GIT_EPEEL` | unavailable peel. |
| `GIT_EMERGECONFLICT` | unresolved merge conflict. |
| `GIT_ITEROVER` | iterator exhausted. |
| `GIT_EAPPLYFAIL` | patch not applicable. |
| `GIT_EUNCHANGED` | unchanged result. |
| `GIT_ENOTSUPPORTED` | unsupported option or operation. |

## `git_error_t`

Public C enum type `git_error_t`.

Encodings: `GIT_ERROR_OS`, `GIT_ERROR_INVALID = 3`, `GIT_ERROR_REFERENCE = 4`, `GIT_ERROR_REPOSITORY = 6`, `GIT_ERROR_CONFIG = 7`, `GIT_ERROR_REGEX = 8`, `GIT_ERROR_ODB`, `GIT_ERROR_INDEX = 10`, `GIT_ERROR_OBJECT = 11`, `GIT_ERROR_NET = 12`, `GIT_ERROR_TREE = 14`, `GIT_ERROR_INDEXER = 15`, `GIT_ERROR_CHECKOUT = 20`, `GIT_ERROR_MERGE = 22`, `GIT_ERROR_FILTER`, `GIT_ERROR_PATCH = 31`.

## `git_filemode_t`

Public C enum type `git_filemode_t`.

Encodings: `GIT_FILEMODE_TREE = 040000`, `GIT_FILEMODE_BLOB`, `GIT_FILEMODE_BLOB_EXECUTABLE`, `GIT_FILEMODE_LINK = 0120000`, `GIT_FILEMODE_COMMIT = 0160000`.

## `git_filter_flag_t`

Public C enum type `git_filter_flag_t`.

Encodings: `GIT_FILTER_DEFAULT = 0`, `GIT_FILTER_ALLOW_UNSAFE = 1`, `GIT_FILTER_NO_SYSTEM_ATTRIBUTES`.

## `git_merge_analysis_t`

Public C enum type `git_merge_analysis_t`.

Encodings: `GIT_MERGE_ANALYSIS_NORMAL = 1`, `GIT_MERGE_ANALYSIS_UP_TO_DATE = 2`, `GIT_MERGE_ANALYSIS_FASTFORWARD = 4`, `GIT_MERGE_ANALYSIS_UNBORN = 8`.

Flags combine with bitwise OR.

## `git_merge_file_favor_t`

Public C enum type `git_merge_file_favor_t`.

Encodings: `GIT_MERGE_FILE_FAVOR_NORMAL = 0`, `GIT_MERGE_FILE_FAVOR_OURS = 1`, `GIT_MERGE_FILE_FAVOR_THEIRS = 2`, `GIT_MERGE_FILE_FAVOR_UNION = 3`.

## `git_merge_preference_t`

Public C enum type `git_merge_preference_t`.

Encodings: `GIT_MERGE_PREFERENCE_NONE = 0`, `GIT_MERGE_PREFERENCE_NO_FASTFORWARD = 1`, `GIT_MERGE_PREFERENCE_FASTFORWARD_ONLY = 2`.

Flags combine with bitwise OR.

## `git_object_t`

Public C enum type `git_object_t`.

Encodings: `GIT_OBJECT_ANY`, `GIT_OBJECT_COMMIT`, `GIT_OBJECT_TREE`, `GIT_OBJECT_BLOB`, `GIT_OBJECT_TAG`.

## `git_oid_t`

Public C enum type `git_oid_t`.

Encodings: `GIT_OID_SHA1`, `GIT_OID_SHA256`.

## `git_rebase_operation_t`

Public C enum type `git_rebase_operation_t`.

Encodings: `GIT_REBASE_OPERATION_PICK = 0`.

## `git_reference_t`

Public C enum type `git_reference_t`.

Encodings: `GIT_REFERENCE_INVALID = 0`, `GIT_REFERENCE_DIRECT`, `GIT_REFERENCE_SYMBOLIC = 2`, `GIT_REFERENCE_ALL = 3`.

## `git_repository_state_t`

Public C enum type `git_repository_state_t`.

Encodings: `GIT_REPOSITORY_STATE_NONE = 0`, `GIT_REPOSITORY_STATE_MERGE = 1`, `GIT_REPOSITORY_STATE_REVERT = 2`, `GIT_REPOSITORY_STATE_CHERRYPICK = 4`, `GIT_REPOSITORY_STATE_REBASE_MERGE = 9`.

## `git_revspec_t`

Public C enum type `git_revspec_t`.

Encodings: `GIT_REVSPEC_RANGE = 2`, `GIT_REVSPEC_MERGE_BASE = 4`.

Flags combine with bitwise OR.

## `git_sort_t`

Public C enum type `git_sort_t`.

Encodings: `GIT_SORT_NONE = 0`, `GIT_SORT_TOPOLOGICAL = 1`, `GIT_SORT_TIME = 2`, `GIT_SORT_REVERSE = 4`.

Flags combine with bitwise OR.

## `git_status_show_t`

Public C enum type `git_status_show_t`.

Encodings: `GIT_STATUS_SHOW_INDEX_AND_WORKDIR`, `GIT_STATUS_SHOW_INDEX_ONLY = 1`, `GIT_STATUS_SHOW_WORKDIR_ONLY = 2`.

## `git_status_t`

Public C enum type `git_status_t`.

Encodings: `GIT_STATUS_CURRENT = 0`, `GIT_STATUS_INDEX_NEW = 1`, `GIT_STATUS_INDEX_MODIFIED = 2`, `GIT_STATUS_INDEX_DELETED = 4`, `GIT_STATUS_INDEX_RENAMED = 8`, `GIT_STATUS_INDEX_TYPECHANGE = 16`, `GIT_STATUS_WT_NEW = 128`, `GIT_STATUS_WT_MODIFIED = 256`, `GIT_STATUS_WT_DELETED = 512`, `GIT_STATUS_WT_TYPECHANGE = 1024`, `GIT_STATUS_WT_RENAMED = 2048`, `GIT_STATUS_IGNORED = 16384`, `GIT_STATUS_CONFLICTED = 32768`.

Flags combine with bitwise OR.

## `git_submodule_ignore_t`

Public C enum type `git_submodule_ignore_t`.

Encodings: `GIT_SUBMODULE_IGNORE_NONE`, `GIT_SUBMODULE_IGNORE_UNTRACKED`, `GIT_SUBMODULE_IGNORE_DIRTY`, `GIT_SUBMODULE_IGNORE_ALL`.

## `git_submodule_status_t`

Public C enum type `git_submodule_status_t`.

Encodings: `GIT_SUBMODULE_STATUS_IN_HEAD = 1`, `GIT_SUBMODULE_STATUS_IN_INDEX = 2`, `GIT_SUBMODULE_STATUS_IN_CONFIG = 4`, `GIT_SUBMODULE_STATUS_IN_WD = 8`, `GIT_SUBMODULE_STATUS_INDEX_ADDED = 16`, `GIT_SUBMODULE_STATUS_INDEX_DELETED = 32`, `GIT_SUBMODULE_STATUS_INDEX_MODIFIED = 64`, `GIT_SUBMODULE_STATUS_WD_UNINITIALIZED = 128`, `GIT_SUBMODULE_STATUS_WD_ADDED = 256`, `GIT_SUBMODULE_STATUS_WD_DELETED = 512`, `GIT_SUBMODULE_STATUS_WD_MODIFIED = 1024`, `GIT_SUBMODULE_STATUS_WD_INDEX_MODIFIED = 2048`, `GIT_SUBMODULE_STATUS_WD_WD_MODIFIED = 4096`, `GIT_SUBMODULE_STATUS_WD_UNTRACKED = 8192`.

Flags combine with bitwise OR.

## `git_treewalk_mode`

Public C enum type `git_treewalk_mode`.

Encodings: `GIT_TREEWALK_PRE`, `GIT_TREEWALK_POST`.

## `GIT_APPLY_CHECK`

C enum constant of `git_apply_flags_t`: `GIT_APPLY_CHECK = 1`.

## `GIT_APPLY_LOCATION_WORKDIR`

C enum constant of `git_apply_location_t`: `GIT_APPLY_LOCATION_WORKDIR = 0`.

## `GIT_BLAME_FIRST_PARENT`

C enum constant of `git_blame_flag_t`: `GIT_BLAME_FIRST_PARENT = 16`.

## `GIT_BLAME_IGNORE_WHITESPACE`

C enum constant of `git_blame_flag_t`: `GIT_BLAME_IGNORE_WHITESPACE = 64`.

## `GIT_BLAME_USE_MAILMAP`

C enum constant of `git_blame_flag_t`: `GIT_BLAME_USE_MAILMAP = 32`.

## `GIT_BRANCH_ALL`

C enum constant of `git_branch_t`: `GIT_BRANCH_ALL = 3`.

## `GIT_BRANCH_LOCAL`

C enum constant of `git_branch_t`: `GIT_BRANCH_LOCAL = 1`.

## `GIT_CHECKOUT_DONT_OVERWRITE_IGNORED`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_DONT_OVERWRITE_IGNORED = 524288`.

## `GIT_CHECKOUT_DONT_UPDATE_INDEX`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_DONT_UPDATE_INDEX = 256`.

## `GIT_CHECKOUT_DRY_RUN`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_DRY_RUN = 16777216`.

## `GIT_CHECKOUT_FORCE`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_FORCE = 2`.

## `GIT_CHECKOUT_NONE`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_NONE = 1073741824`.

## `GIT_CHECKOUT_RECREATE_MISSING`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_RECREATE_MISSING = 4`.

## `GIT_CHECKOUT_REMOVE_IGNORED`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_REMOVE_IGNORED = 64`.

## `GIT_CHECKOUT_REMOVE_UNTRACKED`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_REMOVE_UNTRACKED = 32`.

## `GIT_CHECKOUT_UPDATE_ONLY`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_UPDATE_ONLY = 128`.

## `GIT_CHECKOUT_USE_OURS`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_USE_OURS = 2048`.

## `GIT_CHECKOUT_USE_THEIRS`

C enum constant of `git_checkout_strategy_t`: `GIT_CHECKOUT_USE_THEIRS = 4096`.

## `GIT_CONFIG_LEVEL_APP`

C enum constant of `git_config_level_t`: `GIT_CONFIG_LEVEL_APP = 7`.

## `GIT_CONFIG_LEVEL_GLOBAL`

C enum constant of `git_config_level_t`: `GIT_CONFIG_LEVEL_GLOBAL = 4`.

## `GIT_CONFIG_LEVEL_LOCAL`

C enum constant of `git_config_level_t`: `GIT_CONFIG_LEVEL_LOCAL = 5`.

## `GIT_CONFIG_LEVEL_SYSTEM`

C enum constant of `git_config_level_t`: `GIT_CONFIG_LEVEL_SYSTEM = 2`.

## `GIT_CONFIG_LEVEL_WORKTREE`

C enum constant of `git_config_level_t`: `GIT_CONFIG_LEVEL_WORKTREE = 6`.

## `GIT_CONFIG_LEVEL_XDG`

C enum constant of `git_config_level_t`: `GIT_CONFIG_LEVEL_XDG = 3`.

## `GIT_DELTA_COPIED`

C enum constant of `git_delta_t`: `GIT_DELTA_COPIED = 5`.

## `GIT_DELTA_RENAMED`

C enum constant of `git_delta_t`: `GIT_DELTA_RENAMED = 4`.

## `GIT_DESCRIBE_ALL`

C enum constant of `git_describe_strategy_t`: `GIT_DESCRIBE_ALL = 2`.

## `GIT_DESCRIBE_TAGS`

C enum constant of `git_describe_strategy_t`: `GIT_DESCRIBE_TAGS = 1`.

## `GIT_DIFF_FIND_COPIES`

C enum constant of `git_diff_find_t`: `GIT_DIFF_FIND_COPIES = 4`.

## `GIT_DIFF_FIND_COPIES_FROM_UNMODIFIED`

C enum constant of `git_diff_find_t`: `GIT_DIFF_FIND_COPIES_FROM_UNMODIFIED = 8`.

## `GIT_DIFF_FIND_REMOVE_UNMODIFIED`

C enum constant of `git_diff_find_t`: `GIT_DIFF_FIND_REMOVE_UNMODIFIED = 65536`.

## `GIT_DIFF_FIND_RENAMES`

C enum constant of `git_diff_find_t`: `GIT_DIFF_FIND_RENAMES = 1`.

## `GIT_DIFF_FORCE_BINARY`

C enum constant of `git_diff_option_t`: `GIT_DIFF_FORCE_BINARY = 2097152`.

## `GIT_DIFF_FORCE_TEXT`

C enum constant of `git_diff_option_t`: `GIT_DIFF_FORCE_TEXT = 1048576`.

## `GIT_DIFF_FORMAT_PATCH`

C enum constant of `git_diff_format_t`: `GIT_DIFF_FORMAT_PATCH = 1`.

## `GIT_DIFF_IGNORE_WHITESPACE`

C enum constant of `git_diff_option_t`: `GIT_DIFF_IGNORE_WHITESPACE = 4194304`.

## `GIT_DIFF_IGNORE_WHITESPACE_CHANGE`

C enum constant of `git_diff_option_t`: `GIT_DIFF_IGNORE_WHITESPACE_CHANGE = 8388608`.

## `GIT_DIFF_IGNORE_WHITESPACE_EOL`

C enum constant of `git_diff_option_t`: `GIT_DIFF_IGNORE_WHITESPACE_EOL = 16777216`.

## `GIT_DIFF_INCLUDE_IGNORED`

C enum constant of `git_diff_option_t`: `GIT_DIFF_INCLUDE_IGNORED = 2`.

## `GIT_DIFF_INCLUDE_UNMODIFIED`

C enum constant of `git_diff_option_t`: `GIT_DIFF_INCLUDE_UNMODIFIED = 32`.

## `GIT_DIFF_INCLUDE_UNTRACKED`

C enum constant of `git_diff_option_t`: `GIT_DIFF_INCLUDE_UNTRACKED = 8`.

## `GIT_DIFF_REVERSE`

C enum constant of `git_diff_option_t`: `GIT_DIFF_REVERSE = 1`.

## `GIT_DIFF_SHOW_BINARY`

C enum constant of `git_diff_option_t`: `GIT_DIFF_SHOW_BINARY = 1073741824`.

## `GIT_DIRECTION_FETCH`

C enum constant of `git_direction`: `GIT_DIRECTION_FETCH = 0`.

## `GIT_DIRECTION_PUSH`

C enum constant of `git_direction`: `GIT_DIRECTION_PUSH = 1`.

## `GIT_EMAIL_CREATE_ALWAYS_NUMBER`

C enum constant of `git_email_create_flags_t`: `GIT_EMAIL_CREATE_ALWAYS_NUMBER = 2`.

## `GIT_ENOTFOUND`

C enum constant of `git_error_code`: `GIT_ENOTFOUND = -3`.

## `GIT_ERROR_FILTER`

C enum constant of `git_error_t`: `GIT_ERROR_FILTER = 24`.

## `GIT_ERROR_ODB`

C enum constant of `git_error_t`: `GIT_ERROR_ODB = 9`.

## `GIT_ERROR_OS`

C enum constant of `git_error_t`: `GIT_ERROR_OS = 2`.

## `GIT_EUSER`

C enum constant of `git_error_code`: `GIT_EUSER = -7`.

## `GIT_FETCH_DEPTH_UNSHALLOW`

C enum constant of `git_fetch_depth_t`: `GIT_FETCH_DEPTH_UNSHALLOW = 2147483647`.

## `GIT_FETCH_PRUNE`

C enum constant of `git_fetch_prune_t`: `GIT_FETCH_PRUNE = 1`.

## `GIT_FILEMODE_BLOB`

C enum constant of `git_filemode_t`: `GIT_FILEMODE_BLOB = 0100644`.

## `GIT_FILEMODE_BLOB_EXECUTABLE`

C enum constant of `git_filemode_t`: `GIT_FILEMODE_BLOB_EXECUTABLE = 0100755`.

## `GIT_FILTER_NO_SYSTEM_ATTRIBUTES`

C enum constant of `git_filter_flag_t`: `GIT_FILTER_NO_SYSTEM_ATTRIBUTES = 2`.

## `GIT_FILTER_TO_WORKTREE`

C enum constant of `git_filter_mode_t`: `GIT_FILTER_TO_WORKTREE = 0`.

## `GIT_INDEX_ADD_FORCE`

C enum constant of `git_index_add_option_t`: `GIT_INDEX_ADD_FORCE = 1`.

## `GIT_INDEX_CAPABILITY_IGNORE_CASE`

C enum constant of `git_index_capability_t`: `GIT_INDEX_CAPABILITY_IGNORE_CASE = 1`.

## `GIT_ITEROVER`

C enum constant of `git_error_code`: `GIT_ITEROVER = -31`.

## `GIT_MERGE_FAIL_ON_CONFLICT`

C enum constant of `git_merge_flag_t`: `GIT_MERGE_FAIL_ON_CONFLICT = 2`.

## `GIT_MERGE_FIND_RENAMES`

C enum constant of `git_merge_flag_t`: `GIT_MERGE_FIND_RENAMES = 1`.

## `GIT_OBJECT_ANY`

C enum constant of `git_object_t`: `GIT_OBJECT_ANY = -2`.

## `GIT_OBJECT_BLOB`

C enum constant of `git_object_t`: `GIT_OBJECT_BLOB = 3`.

## `GIT_OBJECT_COMMIT`

C enum constant of `git_object_t`: `GIT_OBJECT_COMMIT = 1`.

## `GIT_OBJECT_TAG`

C enum constant of `git_object_t`: `GIT_OBJECT_TAG = 4`.

## `GIT_OBJECT_TREE`

C enum constant of `git_object_t`: `GIT_OBJECT_TREE = 2`.

## `GIT_OID_SHA1`

C enum constant of `git_oid_t`: `GIT_OID_SHA1 = 1`.

## `GIT_OID_SHA256`

C enum constant of `git_oid_t`: `GIT_OID_SHA256 = 2`.

## `GIT_OPT_SET_SEARCH_PATH`

C enum constant of `git_libnex2_opt_t`: `GIT_OPT_SET_SEARCH_PATH = 5`.

## `GIT_PATHSPEC_FIND_FAILURES`

C enum constant of `git_pathspec_flag_t`: `GIT_PATHSPEC_FIND_FAILURES = 16`.

## `GIT_PATHSPEC_IGNORE_CASE`

C enum constant of `git_pathspec_flag_t`: `GIT_PATHSPEC_IGNORE_CASE = 1`.

## `GIT_PATHSPEC_NO_MATCH_ERROR`

C enum constant of `git_pathspec_flag_t`: `GIT_PATHSPEC_NO_MATCH_ERROR = 8`.

## `GIT_PATHSPEC_USE_CASE`

C enum constant of `git_pathspec_flag_t`: `GIT_PATHSPEC_USE_CASE = 2`.

## `GIT_REFERENCE_DIRECT`

C enum constant of `git_reference_t`: `GIT_REFERENCE_DIRECT = 1`.

## `GIT_REMOTE_DOWNLOAD_TAGS_ALL`

C enum constant of `git_remote_autotag_option_t`: `GIT_REMOTE_DOWNLOAD_TAGS_ALL = 3`.

## `GIT_REMOTE_DOWNLOAD_TAGS_NONE`

C enum constant of `git_remote_autotag_option_t`: `GIT_REMOTE_DOWNLOAD_TAGS_NONE = 2`.

## `GIT_REPOSITORY_INIT_BARE`

C enum constant of `git_repository_init_flag_t`: `GIT_REPOSITORY_INIT_BARE = 1`.

## `GIT_REPOSITORY_INIT_EXTERNAL_TEMPLATE`

C enum constant of `git_repository_init_flag_t`: `GIT_REPOSITORY_INIT_EXTERNAL_TEMPLATE = 32`.

## `GIT_REPOSITORY_INIT_MKPATH`

C enum constant of `git_repository_init_flag_t`: `GIT_REPOSITORY_INIT_MKPATH = 16`.

## `GIT_REPOSITORY_INIT_NO_REINIT`

C enum constant of `git_repository_init_flag_t`: `GIT_REPOSITORY_INIT_NO_REINIT = 2`.

## `GIT_REPOSITORY_OPEN_NO_SEARCH`

C enum constant of `git_repository_open_flag_t`: `GIT_REPOSITORY_OPEN_NO_SEARCH = 1`.

## `GIT_RESET_HARD`

C enum constant of `git_reset_t`: `GIT_RESET_HARD = 3`.

## `GIT_RESET_MIXED`

C enum constant of `git_reset_t`: `GIT_RESET_MIXED = 2`.

## `GIT_RESET_SOFT`

C enum constant of `git_reset_t`: `GIT_RESET_SOFT = 1`.

## `GIT_STASH_APPLY_REINSTATE_INDEX`

C enum constant of `git_stash_apply_flags`: `GIT_STASH_APPLY_REINSTATE_INDEX = 1`.

## `GIT_STASH_INCLUDE_IGNORED`

C enum constant of `git_stash_flags`: `GIT_STASH_INCLUDE_IGNORED = 4`.

## `GIT_STASH_INCLUDE_UNTRACKED`

C enum constant of `git_stash_flags`: `GIT_STASH_INCLUDE_UNTRACKED = 2`.

## `GIT_STASH_KEEP_ALL`

C enum constant of `git_stash_flags`: `GIT_STASH_KEEP_ALL = 8`.

## `GIT_STASH_KEEP_INDEX`

C enum constant of `git_stash_flags`: `GIT_STASH_KEEP_INDEX = 1`.

## `GIT_STATUS_OPT_INCLUDE_UNMODIFIED`

C enum constant of `git_status_opt_t`: `GIT_STATUS_OPT_INCLUDE_UNMODIFIED = 4`.

## `GIT_STATUS_OPT_RENAMES_HEAD_TO_INDEX`

C enum constant of `git_status_opt_t`: `GIT_STATUS_OPT_RENAMES_HEAD_TO_INDEX = 128`.

## `GIT_STATUS_OPT_RENAMES_INDEX_TO_WORKDIR`

C enum constant of `git_status_opt_t`: `GIT_STATUS_OPT_RENAMES_INDEX_TO_WORKDIR = 256`.

## `GIT_STATUS_SHOW_INDEX_AND_WORKDIR`

C enum constant of `git_status_show_t`: `GIT_STATUS_SHOW_INDEX_AND_WORKDIR = 0`.

## `GIT_SUBMODULE_IGNORE_ALL`

C enum constant of `git_submodule_ignore_t`: `GIT_SUBMODULE_IGNORE_ALL = 4`.

## `GIT_SUBMODULE_IGNORE_DIRTY`

C enum constant of `git_submodule_ignore_t`: `GIT_SUBMODULE_IGNORE_DIRTY = 3`.

## `GIT_SUBMODULE_IGNORE_NONE`

C enum constant of `git_submodule_ignore_t`: `GIT_SUBMODULE_IGNORE_NONE = 1`.

## `GIT_SUBMODULE_IGNORE_UNTRACKED`

C enum constant of `git_submodule_ignore_t`: `GIT_SUBMODULE_IGNORE_UNTRACKED = 2`.

## `GIT_TREEWALK_POST`

C enum constant of `git_treewalk_mode`: `GIT_TREEWALK_POST = 1`.

## `GIT_TREEWALK_PRE`

C enum constant of `git_treewalk_mode`: `GIT_TREEWALK_PRE = 0`.

## `GIT_WORKTREE_PRUNE_LOCKED`

C enum constant of `git_worktree_prune_t`: `GIT_WORKTREE_PRUNE_LOCKED = 2`.

## `GIT_WORKTREE_PRUNE_VALID`

C enum constant of `git_worktree_prune_t`: `GIT_WORKTREE_PRUNE_VALID = 1`.

## `GIT_WORKTREE_PRUNE_WORKING_TREE`

C enum constant of `git_worktree_prune_t`: `GIT_WORKTREE_PRUNE_WORKING_TREE = 4`.

## `GIT_APPLY_OPTIONS_INIT`

Public C initializer macro `GIT_APPLY_OPTIONS_INIT` for `git_apply_options`.

```c
git_apply_options value = GIT_APPLY_OPTIONS_INIT;
```

## `GIT_ATTR_HAS_VALUE`

```c
GIT_ATTR_HAS_VALUE(value)
```

Integer boolean expression for a string-valued attribute; `value` is the `const char *` attribute result.

## `GIT_BLAME_OPTIONS_INIT`

Public C initializer macro `GIT_BLAME_OPTIONS_INIT` for `git_blame_options`.

```c
git_blame_options value = GIT_BLAME_OPTIONS_INIT;
```

## `GIT_BUF_INIT`

Public C initializer macro `GIT_BUF_INIT` for `git_buf`.

```c
git_buf value = GIT_BUF_INIT;
```

## `GIT_CHECKOUT_OPTIONS_INIT`

Public C initializer macro `GIT_CHECKOUT_OPTIONS_INIT` for `git_checkout_options`.

```c
git_checkout_options value = GIT_CHECKOUT_OPTIONS_INIT;
```

## `GIT_CLONE_OPTIONS_INIT`

Public C initializer macro `GIT_CLONE_OPTIONS_INIT` for `git_clone_options`.

```c
git_clone_options value = GIT_CLONE_OPTIONS_INIT;
```

## `GIT_COMMIT_CREATE_EXT_OPTIONS_INIT`

Public C initializer macro `GIT_COMMIT_CREATE_EXT_OPTIONS_INIT` for `git_commit_create_ext_options`.

```c
git_commit_create_ext_options value = GIT_COMMIT_CREATE_EXT_OPTIONS_INIT;
```

## `GIT_COMMIT_CREATE_OPTIONS_INIT`

Public C initializer macro `GIT_COMMIT_CREATE_OPTIONS_INIT` for `git_commit_create_options`.

```c
git_commit_create_options value = GIT_COMMIT_CREATE_OPTIONS_INIT;
```

## `GIT_DESCRIBE_FORMAT_OPTIONS_INIT`

Public C initializer macro `GIT_DESCRIBE_FORMAT_OPTIONS_INIT` for `git_describe_format_options`.

```c
git_describe_format_options value = GIT_DESCRIBE_FORMAT_OPTIONS_INIT;
```

## `GIT_DESCRIBE_OPTIONS_INIT`

Public C initializer macro `GIT_DESCRIBE_OPTIONS_INIT` for `git_describe_options`.

```c
git_describe_options value = GIT_DESCRIBE_OPTIONS_INIT;
```

## `GIT_DIFF_FIND_OPTIONS_INIT`

Public C initializer macro `GIT_DIFF_FIND_OPTIONS_INIT` for `git_diff_find_options`.

```c
git_diff_find_options value = GIT_DIFF_FIND_OPTIONS_INIT;
```

## `GIT_DIFF_OPTIONS_INIT`

Public C initializer macro `GIT_DIFF_OPTIONS_INIT` for `git_diff_options`.

```c
git_diff_options value = GIT_DIFF_OPTIONS_INIT;
```

## `GIT_EMAIL_CREATE_OPTIONS_INIT`

Public C initializer macro `GIT_EMAIL_CREATE_OPTIONS_INIT` for `git_email_create_options`.

```c
git_email_create_options value = GIT_EMAIL_CREATE_OPTIONS_INIT;
```

## `GIT_FETCH_OPTIONS_INIT`

Public C initializer macro `GIT_FETCH_OPTIONS_INIT` for `git_fetch_options`.

```c
git_fetch_options value = GIT_FETCH_OPTIONS_INIT;
```

## `GIT_FILTER_DRIVER_PRIORITY`

Public integer priority token `GIT_FILTER_DRIVER_PRIORITY`, accepted by `git_filter_register`.

## `GIT_FILTER_INIT`

Public C initializer macro `GIT_FILTER_INIT` for `git_filter`.

```c
git_filter value = GIT_FILTER_INIT;
```

## `GIT_INDEXER_OPTIONS_INIT`

Public C initializer macro `GIT_INDEXER_OPTIONS_INIT` for `git_indexer_options`.

```c
git_indexer_options value = GIT_INDEXER_OPTIONS_INIT;
```

## `GIT_MERGE_FILE_INPUT_INIT`

Public C initializer macro `GIT_MERGE_FILE_INPUT_INIT` for `git_merge_file_input`.

```c
git_merge_file_input value = GIT_MERGE_FILE_INPUT_INIT;
```

## `GIT_MERGE_FILE_OPTIONS_INIT`

Public C initializer macro `GIT_MERGE_FILE_OPTIONS_INIT` for `git_merge_file_options`.

```c
git_merge_file_options value = GIT_MERGE_FILE_OPTIONS_INIT;
```

## `GIT_MERGE_OPTIONS_INIT`

Public C initializer macro `GIT_MERGE_OPTIONS_INIT` for `git_merge_options`.

```c
git_merge_options value = GIT_MERGE_OPTIONS_INIT;
```

## `GIT_OBJECT_ID_OPTIONS_INIT`

Public C initializer macro `GIT_OBJECT_ID_OPTIONS_INIT` for `git_object_id_options`.

```c
git_object_id_options value = GIT_OBJECT_ID_OPTIONS_INIT;
```

## `GIT_ODB_BACKEND_VERSION`

Public version token `GIT_ODB_BACKEND_VERSION`, accepted by `git_odb_init_backend`.

## `GIT_OID_MAX_HEXSIZE`

Public integer macro `GIT_OID_MAX_HEXSIZE`: storage length for a full hexadecimal identity, excluding its terminating NUL.

## `GIT_PUSH_OPTIONS_INIT`

Public C initializer macro `GIT_PUSH_OPTIONS_INIT` for `git_push_options`.

```c
git_push_options value = GIT_PUSH_OPTIONS_INIT;
```

## `GIT_REBASE_OPTIONS_INIT`

Public C initializer macro `GIT_REBASE_OPTIONS_INIT` for `git_rebase_options`.

```c
git_rebase_options value = GIT_REBASE_OPTIONS_INIT;
```

## `GIT_REPOSITORY_INIT_OPTIONS_INIT`

Public C initializer macro `GIT_REPOSITORY_INIT_OPTIONS_INIT` for `git_repository_init_options`.

```c
git_repository_init_options value = GIT_REPOSITORY_INIT_OPTIONS_INIT;
```

## `GIT_STASH_APPLY_OPTIONS_INIT`

Public C initializer macro `GIT_STASH_APPLY_OPTIONS_INIT` for `git_stash_apply_options`.

```c
git_stash_apply_options value = GIT_STASH_APPLY_OPTIONS_INIT;
```

## `GIT_STASH_SAVE_OPTIONS_INIT`

Public C initializer macro `GIT_STASH_SAVE_OPTIONS_INIT` for `git_stash_save_options`.

```c
git_stash_save_options value = GIT_STASH_SAVE_OPTIONS_INIT;
```

## `GIT_STATUS_OPTIONS_INIT`

Public C initializer macro `GIT_STATUS_OPTIONS_INIT` for `git_status_options`.

```c
git_status_options value = GIT_STATUS_OPTIONS_INIT;
```

## `GIT_STATUS_OPT_DEFAULTS`

Public status-option bit-mask macro `GIT_STATUS_OPT_DEFAULTS`, assignable to `git_status_options.flags`.

## `GIT_SUBMODULE_UPDATE_OPTIONS_INIT`

Public C initializer macro `GIT_SUBMODULE_UPDATE_OPTIONS_INIT` for `git_submodule_update_options`.

```c
git_submodule_update_options value = GIT_SUBMODULE_UPDATE_OPTIONS_INIT;
```

## `GIT_WORKTREE_ADD_OPTIONS_INIT`

Public C initializer macro `GIT_WORKTREE_ADD_OPTIONS_INIT` for `git_worktree_add_options`.

```c
git_worktree_add_options value = GIT_WORKTREE_ADD_OPTIONS_INIT;
```

## `GIT_WORKTREE_PRUNE_OPTIONS_INIT`

Public C initializer macro `GIT_WORKTREE_PRUNE_OPTIONS_INIT` for `git_worktree_prune_options`.

```c
git_worktree_prune_options value = GIT_WORKTREE_PRUNE_OPTIONS_INIT;
```

## `git_apply_options`

Public C structure `git_apply_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_apply_delta_cb delta_cb;` | file-selection callback. |
| `git_apply_hunk_cb hunk_cb;` | hunk-selection callback. |
| `void *payload;` | caller callback context. |
| `unsigned int flags;` | application flags. |

```c
typedef int (*git_apply_delta_cb)( const git_diff_delta *delta, void *payload);
```

```c
typedef int (*git_apply_hunk_cb)( const git_diff_hunk *hunk, void *payload);
```

Callback returns are interpreted as the native callback-selection result and a negative return is propagated as the operation status.

## `git_blame_hunk`

Public C structure `git_blame_hunk` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_oid final_commit_id;` | attributed final commit identity. |
| `size_t final_start_line_number;` | first final line position. |
| `git_signature *final_signature;` | final author identity, or NULL. |
| `git_signature *final_committer;` | final committer identity, or NULL. |
| `git_oid orig_commit_id;` | original commit identity. |
| `const char *orig_path;` | original pathname. |
| `size_t orig_start_line_number;` | first original line position. |
| `git_signature *orig_signature;` | original author identity, or NULL. |
| `git_signature *orig_committer;` | original committer identity, or NULL. |
| `char boundary;` | history-boundary boolean. |

Line positions are one-based.

## `git_blame_options`

Public C structure `git_blame_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `unsigned int flags;` | attribution flags. |
| `git_oid newest_commit;` | newest selected commit identity. |
| `git_oid oldest_commit;` | oldest selected commit identity. |
| `size_t min_line;` | inclusive first line number. |
| `size_t max_line;` | inclusive last line number. |

Zero line bounds and all-zero commit identities represent omitted bounds.

## `git_buf`

Public C structure `git_buf` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `char *ptr;` | pointer to returned bytes. |
| `size_t size;` | byte count, excluding any terminating NUL. |

## `git_checkout_options`

Public C structure `git_checkout_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `unsigned int checkout_strategy;` | checkout strategy bit mask. |
| `int disable_filters;` | filter-disabling flag. |
| `git_strarray paths;` | selected path patterns. |

Checkout-options pointers accept NULL to select default options.

## `git_clone_options`

Public C structure `git_clone_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_checkout_options checkout_opts;` | checkout options. |
| `int bare;` | bare-repository flag. |
| `const char *checkout_branch;` | selected branch name. |

## `git_commit_create_ext_options`

Public C structure `git_commit_create_ext_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `const char *message_encoding;` | message encoding name. |
| `const git_commit_header *extra_headers;` | array of additional headers. |
| `size_t extra_headers_len;` | number of additional headers. |
| `git_commit_signature_cb sign;` | signature callback. |
| `void *payload;` | caller signature context. |

```c
typedef int (*git_commit_signature_cb)( git_commitbuilder *builder, git_repository *repo, const char *commit_content, void *payload);
```

The callback receives `commit_content` as a NUL-terminated string.

## `git_commit_create_options`

Public C structure `git_commit_create_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `unsigned int allow_empty_commit : 1;` | empty-commit permission flag. |
| `const git_signature *author;` | supplied author identity, or NULL. |
| `const git_signature *committer;` | supplied committer identity, or NULL. |

## `git_commit_header`

Public C structure `git_commit_header` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `const char *field;` | header name. |
| `const char *value;` | header text. |

## `git_config_entry`

Public C structure `git_config_entry` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `const char *name;` | normalized configuration key. |
| `const char *value;` | NUL-terminated value text, or NULL for a valueless assignment. |

## `git_config_iterator`

Opaque public C handle `git_config_iterator`; callers exchange pointers through its public functions.

## `git_describe_format_options`

Public C structure `git_describe_format_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `unsigned int abbreviated_size;` | requested minimum abbreviation length. |

## `git_describe_options`

Public C structure `git_describe_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `unsigned int describe_strategy;` | eligible-name selector. |
| `const char *pattern;` | eligible-name pattern. |
| `int only_follow_first_parent;` | first-parent selection flag. |
| `int show_commit_oid_as_fallback;` | identity-fallback flag. |

## `git_diff_delta`

Public C structure `git_diff_delta` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_delta_t status;` | change category. |
| `uint32_t flags;` | difference flags. |
| `uint16_t similarity;` | similarity percentage. |
| `git_diff_file old_file;` | old file description. |
| `git_diff_file new_file;` | new file description. |

## `git_diff_file`

Public C structure `git_diff_file` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_oid id;` | content identity. |
| `const char *path;` | file pathname. |
| `uint16_t mode;` | Git file mode. |

## `git_diff_find_options`

Public C structure `git_diff_find_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | similarity-detection flags. |
| `uint16_t rename_threshold;` | requested rename percentage threshold. |
| `uint16_t copy_threshold;` | requested copy percentage threshold. |
| `git_diff_similarity_metric *metric;` | caller comparison callbacks. |

## `git_diff_hunk`

Public C structure `git_diff_hunk` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `int old_start;` | first old line number. |
| `int old_lines;` | old line count. |
| `int new_start;` | first new line number. |
| `int new_lines;` | new line count. |

## `git_diff_line`

Public C structure `git_diff_line` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `char origin;` | line-kind character. |
| `int old_lineno;` | old line number, or -1 for no old position. |
| `int new_lineno;` | new line number, or -1 for no new position. |
| `size_t content_len;` | content byte count. |
| `const char *content;` | line bytes. |

The origin characters used for textual lines are space (`32`) for context, `+` (`43`) for additions, and `-` (`45`) for deletions. Positions are one-based.

## `git_diff_options`

Public C structure `git_diff_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | comparison flags. |
| `git_strarray pathspec;` | selected path patterns. |
| `uint32_t context_lines;` | requested surrounding context line count. |
| `uint32_t interhunk_lines;` | requested interhunk line count. |

The `flags` field carries comparison selectors including `GIT_DIFF_INCLUDE_IGNORED` and `GIT_DIFF_INCLUDE_UNTRACKED`.

## `git_diff_similarity_metric`

Public C structure `git_diff_similarity_metric` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `int (*file_signature)( void **out, const git_diff_file *file, const char *fullpath, void *payload);` | callback accepting file metadata and its full pathname and returning a caller comparison value through out. |
| `int (*buffer_signature)( void **out, const git_diff_file *file, const char *buf, size_t buflen, void *payload);` | callback accepting file metadata and buffer bytes and returning a comparison value through out. |
| `void (*free_signature)(void *sig, void *payload);` | callback releasing a comparison value. |
| `int (*similarity)(int *score, void *siga, void *sigb, void *payload);` | callback returning a similarity percentage through score. |
| `void *payload;` | caller callback context. |

## `git_email_create_options`

Public C structure `git_email_create_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | email-format flags. |
| `size_t start_number;` | patch numbering value. |

## `git_error`

Public C structure `git_error` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `char *message;` | NUL-terminated diagnostic text, or NULL. |
| `int klass;` | error-category integer. |

## `git_fetch_options`

Public C structure `git_fetch_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_remote_callbacks callbacks;` | transfer and reference callbacks. |
| `git_fetch_prune_t prune;` | pruning selector. |
| `git_remote_autotag_option_t download_tags;` | tag-selection selector. |
| `int depth;` | requested history depth or unshallow selector. |

## `git_filter`

Public C structure `git_filter` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `const char *attributes;` | filter attribute-selection expression. |
| `git_filter_apply_fn apply;` | content-conversion callback. |

```c
typedef int (*git_filter_apply_fn)( git_filter *self, void **payload, git_buf *to, const git_buf *from, const git_filter_source *src);
```

## `git_index_entry`

Public C structure `git_index_entry` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t mode;` | Git file mode. |
| `git_oid id;` | content identity. |
| `const char *path;` | repository-relative pathname. |

## `git_indexer_options`

Public C structure `git_indexer_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_odb *odb;` | database supplying prerequisite objects. |

## `git_indexer_progress`

Public C structure `git_indexer_progress` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `unsigned int total_objects;` | total object count. |
| `unsigned int received_objects;` | received object count. |
| `size_t received_bytes;` | received byte count. |

## `git_merge_file_input`

Public C structure `git_merge_file_input` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `const char *ptr;` | input bytes. |
| `size_t size;` | input byte count. |

## `git_merge_file_options`

Public C structure `git_merge_file_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_merge_file_favor_t favor;` | conflict-policy selector. |

## `git_merge_file_result`

Public C structure `git_merge_file_result` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `unsigned int automergeable;` | resolved-content boolean. |
| `const char *ptr;` | result bytes. |
| `size_t len;` | result byte count. |

## `git_merge_options`

Public C structure `git_merge_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | merge flags. |
| `git_merge_file_favor_t file_favor;` | file conflict policy selector. |

Merge-options pointers accept NULL to select default options.

## `git_object_id_options`

Public C structure `git_object_id_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_object_t object_type;` | object kind. |
| `git_oid_t oid_type;` | object identity format. |

## `git_odb_backend`

Public C structure `git_odb_backend` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `int (*read)( void **, size_t *, git_object_t *, git_odb_backend *, const git_oid *);` | read callback with data, byte length and object kind outputs. |
| `int (*write)( git_odb_backend *, const git_oid *, const void *, size_t, git_object_t);` | write callback receiving identity, data bytes, length and kind. |
| `void (*free)(git_odb_backend *);` | backend release callback. |

A successful `read` fills its first three output parameters with the data pointer, byte count and object kind. `write` receives the object identity and the exact input bytes and kind. Callback statuses use the native integer status convention.

## `git_oid`

Public C object-identity value type `git_oid`. Callers can declare it on the stack, copy and assign complete values, and pass its address to the identity and object APIs.

## `git_oidarray`

Public C structure `git_oidarray` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_oid *ids;` | array of object identities. |
| `size_t count;` | number of identities. |

## `git_push_options`

Public C structure `git_push_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_remote_callbacks callbacks;` | push callbacks. |

## `git_rebase_operation`

Public C structure `git_rebase_operation` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_rebase_operation_t type;` | operation kind. |
| `const git_oid id;` | selected commit identity. |

## `git_rebase_options`

Public C structure `git_rebase_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `int inmemory;` | isolated-result flag. |

## `git_reference_iterator`

Opaque public C handle `git_reference_iterator`; callers exchange pointers through its public functions.

## `git_remote_callbacks`

Public C structure `git_remote_callbacks` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_indexer_progress_cb transfer_progress;` | callback receiving transfer progress. |
| `git_push_update_reference_cb push_update_reference;` | callback receiving destination reference name and nullable rejection diagnostic. |
| `int (*update_refs)( const char *refname, const git_oid *a, const git_oid *b, git_refspec *spec, void *data);` | callback receiving reference name, old identity, new identity and reference mapping. |

For `update_refs`, `a` and `b` carry the old and new identities; an all-zero identity denotes an absent endpoint. For `push_update_reference`, a NULL status denotes acceptance; a non-NULL status carries a rejection diagnostic. Diagnostic sentences have no fixed wording.

```c
typedef int (*git_indexer_progress_cb)(const git_indexer_progress *stats, void *payload);
```

```c
typedef int (*git_push_update_reference_cb)(const char *refname, const char *status, void *data);
```

## `git_remote_head`

Public C structure `git_remote_head` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_oid oid;` | advertised object identity. |
| `char *name;` | advertised reference name. |
| `char *symref_target;` | symbolic target reference name, or NULL. |

## `git_repository_init_options`

Public C structure `git_repository_init_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | initialization flags. |
| `const char *initial_head;` | initial branch name. |
| `const char *template_path;` | template directory pathname. |
| `git_oid_t oid_type;` | object identity format. |

## `git_revspec`

Public C structure `git_revspec` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_object *from;` | first resolved endpoint. |
| `git_object *to;` | second resolved endpoint. |
| `unsigned int flags;` | revision-expression kind mask. |

The kind mask is `GIT_REVSPEC_RANGE` for an exclusion range and its bitwise combination with `GIT_REVSPEC_MERGE_BASE` for a symmetric range.

## `git_signature`

Public C structure `git_signature` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `char *name;` | person name. |
| `char *email;` | email address. |
| `git_time when;` | timestamp and timezone. |

`when.time` is signed epoch seconds; `when.offset` is the timezone offset in minutes. Both are integer fields.

## `git_stash_apply_options`

Public C structure `git_stash_apply_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | stash-application flags. |

## `git_stash_save_options`

Public C structure `git_stash_save_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | stash-selection flags. |
| `const git_signature *stasher;` | stash actor identity. |
| `const char *message;` | stash description. |

## `git_status_entry`

Public C structure `git_status_entry` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_status_t status;` | status bit mask. |
| `git_diff_delta *head_to_index;` | HEAD-to-index difference, or NULL. |
| `git_diff_delta *index_to_workdir;` | index-to-working-directory difference, or NULL. |

## `git_status_options`

Public C structure `git_status_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_status_show_t show;` | comparison selector. |
| `unsigned int flags;` | status flags. |
| `git_strarray pathspec;` | selected path patterns. |

The `show` field carries the comparison selector; the output is a status list handle.

## `git_strarray`

Public C structure `git_strarray` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `char **strings;` | array of NUL-terminated strings. |
| `size_t count;` | number of strings. |

## `git_submodule_update_options`

Public C structure `git_submodule_update_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `int allow_fetch;` | fetch permission flag. |

## `git_worktree_add_options`

Public C structure `git_worktree_add_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `git_reference *ref;` | selected branch reference. |

The `ref` field is nullable; the output handle identifies the worktree created at the supplied path.

## `git_worktree_prune_options`

Public C structure `git_worktree_prune_options` with these exchanged members:

| Member declaration | Meaning |
| --- | --- |
| `uint32_t flags;` | pruning flags. |

## `git_annotated_commit`

Opaque public C handle:

```c
typedef struct git_annotated_commit git_annotated_commit;
```

## `git_blame`

Opaque public C handle:

```c
typedef struct git_blame git_blame;
```

## `git_blob`

Opaque public C handle:

```c
typedef struct git_blob git_blob;
```

## `git_branch_iterator`

Opaque public C handle:

```c
typedef struct git_branch_iterator git_branch_iterator;
```

## `git_commit`

Opaque public C handle:

```c
typedef struct git_commit git_commit;
```

## `git_commitbuilder`

Opaque public C handle:

```c
typedef struct git_commitbuilder git_commitbuilder;
```

## `git_config`

Opaque public C handle:

```c
typedef struct git_config git_config;
```

## `git_describe_result`

Opaque public C handle:

```c
typedef struct git_describe_result git_describe_result;
```

## `git_diff`

Opaque public C handle:

```c
typedef struct git_diff git_diff;
```

## `git_filter_list`

Opaque public C handle:

```c
typedef struct git_filter_list git_filter_list;
```

## `git_filter_source`

Opaque public C handle:

```c
typedef struct git_filter_source git_filter_source;
```

## `git_index`

Opaque public C handle:

```c
typedef struct git_index git_index;
```

## `git_index_conflict_iterator`

Opaque public C handle:

```c
typedef struct git_index_conflict_iterator git_index_conflict_iterator;
```

## `git_index_iterator`

Opaque public C handle:

```c
typedef struct git_index_iterator git_index_iterator;
```

## `git_indexer`

Opaque public C handle:

```c
typedef struct git_indexer git_indexer;
```

## `git_mailmap`

Opaque public C handle:

```c
typedef struct git_mailmap git_mailmap;
```

## `git_note`

Opaque public C handle:

```c
typedef struct git_note git_note;
```

## `git_note_iterator`

Opaque public C handle:

```c
typedef struct git_iterator git_note_iterator;
```

## `git_object`

Opaque public C handle:

```c
typedef struct git_object git_object;
```

## `git_odb`

Opaque public C handle:

```c
typedef struct git_odb git_odb;
```

## `git_odb_object`

Opaque public C handle:

```c
typedef struct git_odb_object git_odb_object;
```

## `git_packbuilder`

Opaque public C handle:

```c
typedef struct git_packbuilder git_packbuilder;
```

## `git_patch`

Opaque public C handle:

```c
typedef struct git_patch git_patch;
```

## `git_pathspec`

Opaque public C handle:

```c
typedef struct git_pathspec git_pathspec;
```

## `git_pathspec_match_list`

Opaque public C handle:

```c
typedef struct git_pathspec_match_list git_pathspec_match_list;
```

## `git_rebase`

Opaque public C handle:

```c
typedef struct git_rebase git_rebase;
```

## `git_reference`

Opaque public C handle:

```c
typedef struct git_reference git_reference;
```

## `git_reflog`

Opaque public C handle:

```c
typedef struct git_reflog git_reflog;
```

## `git_reflog_entry`

Opaque public C handle:

```c
typedef struct git_reflog_entry git_reflog_entry;
```

## `git_refspec`

Opaque public C handle:

```c
typedef struct git_refspec git_refspec;
```

## `git_remote`

Opaque public C handle:

```c
typedef struct git_remote git_remote;
```

## `git_repository`

Opaque public C handle:

```c
typedef struct git_repository git_repository;
```

## `git_revwalk`

Opaque public C handle:

```c
typedef struct git_revwalk git_revwalk;
```

## `git_status_list`

Opaque public C handle:

```c
typedef struct git_status_list git_status_list;
```

## `git_submodule`

Opaque public C handle:

```c
typedef struct git_submodule git_submodule;
```

## `git_tag`

Opaque public C handle:

```c
typedef struct git_tag git_tag;
```

## `git_transaction`

Opaque public C handle:

```c
typedef struct git_transaction git_transaction;
```

## `git_tree`

Opaque public C handle:

```c
typedef struct git_tree git_tree;
```

## `git_tree_entry`

Opaque public C handle:

```c
typedef struct git_tree_entry git_tree_entry;
```

## `git_treebuilder`

Opaque public C handle:

```c
typedef struct git_treebuilder git_treebuilder;
```

## `git_worktree`

Opaque public C handle:

```c
typedef struct git_worktree git_worktree;
```

## `git_annotated_commit_free`

```c
void git_annotated_commit_free( git_annotated_commit *commit);
```

## `git_annotated_commit_from_ref`

```c
int git_annotated_commit_from_ref( git_annotated_commit **out, git_repository *repo, const git_reference *ref);
```

Returns native integer status.

Typed result output: `out`.

## `git_annotated_commit_lookup`

```c
int git_annotated_commit_lookup( git_annotated_commit **out, git_repository *repo, const git_oid *id);
```

Returns native integer status.

Typed result output: `out`.

## `git_apply`

```c
int git_apply( git_repository *repo, git_diff *diff, git_apply_location_t location, const git_apply_options *options);
```

Returns native integer status.

`location` is the destination enum. The options pointer accepts NULL. A not-applicable result uses `GIT_EAPPLYFAIL`.

## `git_apply_to_tree`

```c
int git_apply_to_tree( git_index **out, git_repository *repo, git_tree *preimage, git_diff *diff, const git_apply_options *options);
```

Returns native integer status.

Typed result output: `out`.

The result is a `git_index *` output. The options pointer accepts NULL.

## `git_attr_foreach`

```c
int git_attr_foreach( git_repository *repo, uint32_t flags, const char *path, git_attr_foreach_cb callback, void *payload);
```

Returns native integer status.

```c
typedef int (*git_attr_foreach_cb)(const char *name, const char *value, void *payload);
```

## `git_attr_get`

```c
int git_attr_get( const char **value_out, git_repository *repo, uint32_t flags, const char *path, const char *name);
```

Returns native integer status.

The flags selectors are `GIT_ATTR_CHECK_FILE_THEN_INDEX = 0`, `GIT_ATTR_CHECK_INDEX_THEN_FILE = 1` and `GIT_ATTR_CHECK_INDEX_ONLY = 2`.

## `git_attr_value`

```c
git_attr_value_t git_attr_value(const char *attr);
```

Returns the attribute-state enum encoding.

## `git_blame_buffer`

```c
int git_blame_buffer( git_blame **out, git_blame *base, const char *buffer, size_t buffer_len);
```

Returns native integer status.

Typed result output: `out`.

## `git_blame_file`

```c
int git_blame_file( git_blame **out, git_repository *repo, const char *path, git_blame_options *options);
```

Returns native integer status.

Typed result output: `out`.

The options pointer accepts NULL to select default options.

## `git_blame_free`

```c
void git_blame_free(git_blame *blame);
```

## `git_blame_hunk_byline`

```c
const git_blame_hunk * git_blame_hunk_byline( git_blame *blame, size_t lineno);
```

Returns `const git_blame_hunk *`.

The line argument is one-based. Returns a hunk pointer, or NULL for an uncovered line.

An all-zero final_commit_id denotes uncommitted content.

## `git_blob_create_from_buffer`

```c
int git_blob_create_from_buffer( git_oid *id, git_repository *repo, const void *buffer, size_t len);
```

Returns native integer status.

Typed result output: `id`.

## `git_blob_create_from_disk`

```c
int git_blob_create_from_disk( git_oid *id, git_repository *repo, const char *path);
```

Returns native integer status.

Typed result output: `id`.

## `git_blob_create_from_workdir`

```c
int git_blob_create_from_workdir(git_oid *id, git_repository *repo, const char *relative_path);
```

Returns native integer status.

Typed result output: `id`.

## `git_blob_free`

```c
void git_blob_free(git_blob *blob);
```

## `git_blob_lookup`

```c
int git_blob_lookup( git_blob **blob, git_repository *repo, const git_oid *id);
```

Returns native integer status.

Typed result output: `blob`.

## `git_blob_rawcontent`

```c
const void * git_blob_rawcontent(const git_blob *blob);
```

Returns `const void *`.

Returns the blob-content pointer. Read the byte count with `git_blob_rawsize`.

## `git_blob_rawsize`

```c
git_object_size_t git_blob_rawsize(const git_blob *blob);
```

Returns the count as `git_object_size_t`.

Returns the blob-content byte count.

## `git_branch_create`

```c
int git_branch_create( git_reference **out, git_repository *repo, const char *branch_name, const git_commit *target, int force);
```

Returns native integer status.

Typed result output: `out`.

The branch-name argument is the branch name without the `refs/heads/` prefix.

## `git_branch_delete`

```c
int git_branch_delete(git_reference *branch);
```

Returns native integer status.

## `git_branch_is_checked_out`

```c
int git_branch_is_checked_out( const git_reference *branch);
```

Returns 0 for false, 1 for true, or a negative failure status.

## `git_branch_iterator_free`

```c
void git_branch_iterator_free(git_branch_iterator *iter);
```

## `git_branch_iterator_new`

```c
int git_branch_iterator_new( git_branch_iterator **out, git_repository *repo, git_branch_t list_flags);
```

Returns native integer status.

Typed result output: `out`.

## `git_branch_lookup`

```c
int git_branch_lookup( git_reference **out, git_repository *repo, const char *branch_name, git_branch_t branch_type);
```

Returns native integer status.

Typed result output: `out`.

The branch-name argument is the branch name without the `refs/heads/` prefix.

## `git_branch_move`

```c
int git_branch_move( git_reference **out, git_reference *branch, const char *new_branch_name, int force);
```

Returns native integer status.

Typed result output: `out`.

The branch-name argument is the branch name without the `refs/heads/` prefix.

## `git_branch_next`

```c
int git_branch_next( git_reference **out, git_branch_t *out_type, git_branch_iterator *iter);
```

Returns native integer status.

Typed result outputs: `out`, `out_type`.

Each successful call fills the reference pointer and branch-kind output; `GIT_ITEROVER` denotes exhaustion.

## `git_branch_set_upstream`

```c
int git_branch_set_upstream( git_reference *branch, const char *branch_name);
```

Returns native integer status.

A NULL branch-name argument requests removal of the association.

## `git_branch_upstream`

```c
int git_branch_upstream( git_reference **out, const git_reference *branch);
```

Returns native integer status.

Typed result output: `out`.

## `git_buf_dispose`

```c
void git_buf_dispose(git_buf *buffer);
```

## `git_buf_grow`

```c
int git_buf_grow(git_buf *buffer, size_t target_size);
```

Returns native integer status.

The supplied `git_buf` exposes writable `ptr` storage after a successful call.

## `git_checkout_head`

```c
int git_checkout_head( git_repository *repo, const git_checkout_options *opts);
```

Returns native integer status.

## `git_checkout_index`

```c
int git_checkout_index( git_repository *repo, git_index *index, const git_checkout_options *opts);
```

Returns native integer status.

## `git_checkout_tree`

```c
int git_checkout_tree( git_repository *repo, const git_object *treeish, const git_checkout_options *opts);
```

Returns native integer status.

`GIT_ECONFLICT` with `GIT_ERROR_CHECKOUT` denotes a checkout conflict.

## `git_cherrypick`

```c
int git_cherrypick( git_repository *repo, git_commit *commit, const git_cherrypick_options *cherrypick_options);
```

Returns native integer status.

The options pointer accepts NULL to select default options.

## `git_cherrypick_commit`

```c
int git_cherrypick_commit( git_index **out, git_repository *repo, git_commit *cherrypick_commit, git_commit *our_commit, unsigned int mainline, const git_merge_options *merge_options);
```

Returns native integer status.

Typed result output: `out`.

## `git_clone`

```c
int git_clone( git_repository **out, const char *url, const char *local_path, const git_clone_options *options);
```

Returns native integer status.

Typed result output: `out`.

The options pointer accepts NULL to select default options.

The created remote is named `origin`.

## `git_commit_amend`

```c
int git_commit_amend( git_oid *id, const git_commit *commit_to_amend, const char *update_ref, const git_signature *author, const git_signature *committer, const char *message_encoding, const char *message, const git_tree *tree);
```

Returns native integer status.

The reference argument and each replacement pointer accept NULL.

## `git_commit_author`

```c
const git_signature * git_commit_author(const git_commit *commit);
```

Returns `const git_signature *`.

## `git_commit_author_with_mailmap`

```c
int git_commit_author_with_mailmap( git_signature **out, const git_commit *commit, const git_mailmap *mailmap);
```

Returns native integer status.

Typed result output: `out`.

The output is an owned `git_signature *`; release it with `git_signature_free`.

## `git_commit_body`

```c
const char * git_commit_body(git_commit *commit);
```

Returns `const char *`.

Returns body text, or NULL.

## `git_commit_committer`

```c
const git_signature * git_commit_committer(const git_commit *commit);
```

Returns `const git_signature *`.

## `git_commit_committer_with_mailmap`

```c
int git_commit_committer_with_mailmap( git_signature **out, const git_commit *commit, const git_mailmap *mailmap);
```

Returns native integer status.

Typed result output: `out`.

The output is an owned `git_signature *`; release it with `git_signature_free`.

## `git_commit_create`

```c
int git_commit_create( git_oid *id, git_repository *repo, const char *update_ref, const git_signature *author, const git_signature *committer, const char *message_encoding, const char *message, const git_tree *tree, size_t parent_count, const git_commit *parents[]);
```

Returns native integer status.

The reference argument accepts NULL; parent count accompanies the parent pointer array.

## `git_commit_create_ext`

```c
int git_commit_create_ext( git_oid *id_out, git_repository *repo, const git_signature *author, const git_signature *committer, const char *message, const git_tree *tree, size_t parent_count, git_commit * const parents[], const git_commit_create_ext_options *opts);
```

Returns native integer status.

The options pointer accepts NULL; parent count accompanies the parent pointer array.

## `git_commit_create_from_stage`

```c
int git_commit_create_from_stage( git_oid *id, git_repository *repo, const char *message, const git_commit_create_options *opts);
```

Returns native integer status.

The options pointer accepts NULL. An unresolved staged result is reported by a negative status with `GIT_ERROR_INDEX`; unchanged uses `GIT_EUNCHANGED`. Missing identity information uses `GIT_ERROR` with `GIT_ERROR_CONFIG`.

## `git_commit_extract_signature`

```c
int git_commit_extract_signature(git_buf *signature, git_buf *signed_data, git_repository *repo, git_oid *commit_id, const char *field);
```

Returns native integer status.

`signature` carries the selected signature bytes; `signed_data` carries the unsigned commit bytes. Both are byte-counted `git_buf` outputs. `field` accepts NULL.

A NULL field selects the `gpgsig` header.

## `git_commit_free`

```c
void git_commit_free(git_commit *commit);
```

## `git_commit_id`

```c
const git_oid * git_commit_id(const git_commit *commit);
```

Returns `const git_oid *`.

## `git_commit_lookup`

```c
int git_commit_lookup( git_commit **commit, git_repository *repo, const git_oid *id);
```

Returns native integer status.

Typed result output: `commit`.

## `git_commit_message_encoding`

```c
const char * git_commit_message_encoding(const git_commit *commit);
```

Returns `const char *`.

Returns the message encoding name, or NULL.

## `git_commit_message_raw`

```c
const char * git_commit_message_raw(const git_commit *commit);
```

Returns `const char *`.

Returns raw message text.

## `git_commit_nth_gen_ancestor`

```c
int git_commit_nth_gen_ancestor( git_commit **ancestor, const git_commit *commit, unsigned int n);
```

Returns native integer status.

The generation argument is an unsigned integer.

## `git_commit_parent`

```c
int git_commit_parent( git_commit **out, const git_commit *commit, unsigned int n);
```

Returns native integer status.

Typed result output: `out`.

The parent index is zero-based.

## `git_commit_parent_id`

```c
const git_oid * git_commit_parent_id( const git_commit *commit, unsigned int n);
```

Returns `const git_oid *`.

The parent index is zero-based.

## `git_commit_parentcount`

```c
unsigned int git_commit_parentcount(const git_commit *commit);
```

Returns the count as `unsigned int`.

## `git_commit_raw_header`

```c
const char * git_commit_raw_header(const git_commit *commit);
```

Returns `const char *`.

Returns the commit-header text.

## `git_commit_summary`

```c
const char * git_commit_summary(git_commit *commit);
```

Returns `const char *`.

Returns summary text.

## `git_commit_tree`

```c
int git_commit_tree(git_tree **tree_out, const git_commit *commit);
```

Returns native integer status.

Typed result output: `tree_out`.

## `git_commit_tree_id`

```c
const git_oid * git_commit_tree_id(const git_commit *commit);
```

Returns `const git_oid *`.

## `git_commitbuilder_add_header`

```c
int git_commitbuilder_add_header( git_commitbuilder *builder, const char *field, const char *value);
```

Returns native integer status.

## `git_config_add_file_ondisk`

```c
int git_config_add_file_ondisk( git_config *cfg, const char *path, git_config_level_t level, const git_repository *repo, int force);
```

Returns native integer status.

## `git_config_delete_entry`

```c
int git_config_delete_entry(git_config *cfg, const char *name);
```

Returns native integer status.

## `git_config_delete_multivar`

```c
int git_config_delete_multivar( git_config *cfg, const char *name, const char *regexp);
```

Returns native integer status.

 Invalid-pattern refusals use a negative status with `GIT_ERROR_REGEX`.

## `git_config_foreach`

```c
int git_config_foreach( const git_config *cfg, git_config_foreach_cb callback, void *payload);
```

Returns native integer status.

The callback receives a `const git_config_entry *` and caller payload.

```c
typedef int (*git_config_foreach_cb)(const git_config_entry *entry, void *payload);
```

## `git_config_foreach_match`

```c
int git_config_foreach_match( const git_config *cfg, const char *regexp, git_config_foreach_cb callback, void *payload);
```

Returns native integer status.

The callback receives a `const git_config_entry *` and caller payload. Invalid-pattern refusals use a negative status with `GIT_ERROR_REGEX`.

```c
typedef int (*git_config_foreach_cb)(const git_config_entry *entry, void *payload);
```

## `git_config_free`

```c
void git_config_free(git_config *cfg);
```

## `git_config_get_bool`

```c
int git_config_get_bool( int *out, const git_config *cfg, const char *name);
```

Returns native integer status.

Typed result output: `out`.

The output integer uses 0 for false and 1 for true. Invalid-value refusals use a negative status with `GIT_ERROR_CONFIG`.

## `git_config_get_int32`

```c
int git_config_get_int32( int32_t *out, const git_config *cfg, const char *name);
```

Returns native integer status.

Typed result output: `out`.

The output is a signed 32-bit integer. Invalid-value refusals use a negative status with `GIT_ERROR_CONFIG`.

## `git_config_get_int64`

```c
int git_config_get_int64( int64_t *out, const git_config *cfg, const char *name);
```

Returns native integer status.

Typed result output: `out`.

The output is a signed 64-bit integer. Invalid-value refusals use a negative status with `GIT_ERROR_CONFIG`.

## `git_config_get_multivar_foreach`

```c
int git_config_get_multivar_foreach( const git_config *cfg, const char *name, const char *regexp, git_config_foreach_cb callback, void *payload);
```

Returns native integer status.

The callback receives a `const git_config_entry *` and caller payload.

```c
typedef int (*git_config_foreach_cb)(const git_config_entry *entry, void *payload);
```

## `git_config_get_path`

```c
int git_config_get_path( git_buf *out, const git_config *cfg, const char *name);
```

Returns native integer status.

Typed result output: `out`.

The output buffer carries pathname text. Invalid-value refusals use a negative status with `GIT_ERROR_CONFIG`.

## `git_config_get_string_buf`

```c
int git_config_get_string_buf( git_buf *out, const git_config *cfg, const char *name);
```

Returns native integer status.

Typed result output: `out`.

The output buffer carries configuration value text. Invalid-key refusals use `GIT_EINVALIDSPEC`; a configuration refusal uses a negative status with `GIT_ERROR_CONFIG`.

## `git_config_iterator_free`

```c
void git_config_iterator_free(git_config_iterator *iter);
```

## `git_config_lock`

```c
int git_config_lock(git_transaction **tx, git_config *cfg);
```

Returns native integer status.

## `git_config_multivar_iterator_new`

```c
int git_config_multivar_iterator_new( git_config_iterator **out, const git_config *cfg, const char *name, const char *regexp);
```

Returns native integer status.

Typed result output: `out`.

## `git_config_new`

```c
int git_config_new(git_config **out);
```

Returns native integer status.

Typed result output: `out`.

## `git_config_next`

```c
int git_config_next( git_config_entry **entry, git_config_iterator *iter);
```

Returns native integer status.

Typed result output: `entry`.

Each successful call fills the entry pointer; `GIT_ITEROVER` denotes exhaustion.

## `git_config_open_level`

```c
int git_config_open_level( git_config **out, const git_config *parent, git_config_level_t level);
```

Returns native integer status.

Typed result output: `out`.

## `git_config_open_ondisk`

```c
int git_config_open_ondisk(git_config **out, const char *path);
```

Returns native integer status.

Typed result output: `out`.

The path names a Git configuration text file. Invalid configuration uses a negative status with `GIT_ERROR_CONFIG`.

## `git_config_set_bool`

```c
int git_config_set_bool(git_config *cfg, const char *name, int value);
```

Returns native integer status.

## `git_config_set_int32`

```c
int git_config_set_int32(git_config *cfg, const char *name, int32_t value);
```

Returns native integer status.

## `git_config_set_int64`

```c
int git_config_set_int64(git_config *cfg, const char *name, int64_t value);
```

Returns native integer status.

## `git_config_set_multivar`

```c
int git_config_set_multivar( git_config *cfg, const char *name, const char *regexp, const char *value);
```

Returns native integer status.

 Invalid-pattern refusals use a negative status with `GIT_ERROR_REGEX`.

## `git_config_set_string`

```c
int git_config_set_string( git_config *cfg, const char *name, const char *value);
```

Returns native integer status.

 Invalid-key refusals use `GIT_EINVALIDSPEC`; a configuration refusal uses a negative status with `GIT_ERROR_CONFIG`.

## `git_config_set_writeorder`

```c
int git_config_set_writeorder( git_config *cfg, git_config_level_t *levels, size_t len);
```

Returns native integer status.

## `git_config_snapshot`

```c
int git_config_snapshot(git_config **out, git_config *config);
```

Returns native integer status.

Typed result output: `out`.

## `git_describe_commit`

```c
int git_describe_commit( git_describe_result **result, git_object *committish, git_describe_options *opts);
```

Returns native integer status.

Typed result output: `result`.

## `git_describe_format`

```c
int git_describe_format( git_buf *out, const git_describe_result *result, const git_describe_format_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains ASCII text in one of these forms: `<name>`, `<name>-<distance>-g<abbreviation>`, or `<abbreviation>`. `distance` is a decimal commit count; `abbreviation` is lowercase hexadecimal.

## `git_describe_result_free`

```c
void git_describe_result_free(git_describe_result *result);
```

## `git_diff_blob_to_buffer`

```c
int git_diff_blob_to_buffer( const git_blob *old_blob, const char *old_as_path, const char *buffer, size_t buffer_len, const char *buffer_as_path, const git_diff_options *options, git_diff_file_cb file_cb, git_diff_binary_cb binary_cb, git_diff_hunk_cb hunk_cb, git_diff_line_cb line_cb, void *payload);
```

Returns native integer status.

```c
typedef int (*git_diff_binary_cb)( const git_diff_delta *delta, const git_diff_binary *binary, void *payload);
```

```c
typedef int (*git_diff_file_cb)( const git_diff_delta *delta, float progress, void *payload);
```

```c
typedef int (*git_diff_hunk_cb)( const git_diff_delta *delta, const git_diff_hunk *hunk, void *payload);
```

```c
typedef int (*git_diff_line_cb)( const git_diff_delta *delta, const git_diff_hunk *hunk, const git_diff_line *line, void *payload);
```

## `git_diff_blobs`

```c
int git_diff_blobs( const git_blob *old_blob, const char *old_as_path, const git_blob *new_blob, const char *new_as_path, const git_diff_options *options, git_diff_file_cb file_cb, git_diff_binary_cb binary_cb, git_diff_hunk_cb hunk_cb, git_diff_line_cb line_cb, void *payload);
```

Returns native integer status.

```c
typedef int (*git_diff_binary_cb)( const git_diff_delta *delta, const git_diff_binary *binary, void *payload);
```

```c
typedef int (*git_diff_file_cb)( const git_diff_delta *delta, float progress, void *payload);
```

```c
typedef int (*git_diff_hunk_cb)( const git_diff_delta *delta, const git_diff_hunk *hunk, void *payload);
```

```c
typedef int (*git_diff_line_cb)( const git_diff_delta *delta, const git_diff_hunk *hunk, const git_diff_line *line, void *payload);
```

Raw-content comparison APIs use a NULL blob or content input to denote an absent comparison side.

## `git_diff_buffers`

```c
int git_diff_buffers( const void *old_buffer, size_t old_len, const char *old_as_path, const void *new_buffer, size_t new_len, const char *new_as_path, const git_diff_options *options, git_diff_file_cb file_cb, git_diff_binary_cb binary_cb, git_diff_hunk_cb hunk_cb, git_diff_line_cb line_cb, void *payload);
```

Returns native integer status.

```c
typedef int (*git_diff_binary_cb)( const git_diff_delta *delta, const git_diff_binary *binary, void *payload);
```

```c
typedef int (*git_diff_file_cb)( const git_diff_delta *delta, float progress, void *payload);
```

```c
typedef int (*git_diff_hunk_cb)( const git_diff_delta *delta, const git_diff_hunk *hunk, void *payload);
```

```c
typedef int (*git_diff_line_cb)( const git_diff_delta *delta, const git_diff_hunk *hunk, const git_diff_line *line, void *payload);
```

## `git_diff_find_similar`

```c
int git_diff_find_similar( git_diff *diff, const git_diff_find_options *options);
```

Returns native integer status.

## `git_diff_free`

```c
void git_diff_free(git_diff *diff);
```

## `git_diff_from_buffer`

```c
int git_diff_from_buffer( git_diff **out, const char *content, size_t content_len);
```

Returns native integer status.

Typed result output: `out`.

The input is a Git patch byte buffer and its byte count. A parsing refusal uses `GIT_ERROR` with `GIT_ERROR_PATCH`.

## `git_diff_get_delta`

```c
const git_diff_delta * git_diff_get_delta( const git_diff *diff, size_t idx);
```

Returns `const git_diff_delta *`.

The delta index is zero-based.

## `git_diff_index_to_workdir`

```c
int git_diff_index_to_workdir( git_diff **diff, git_repository *repo, git_index *index, const git_diff_options *opts);
```

Returns native integer status.

## `git_diff_num_deltas`

```c
size_t git_diff_num_deltas(const git_diff *diff);
```

Returns the count as `size_t`.

## `git_diff_to_buf`

```c
int git_diff_to_buf( git_buf *out, git_diff *diff, git_diff_format_t format);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains a Git patch when `format` is `GIT_DIFF_FORMAT_PATCH`.

## `git_diff_tree_to_index`

```c
int git_diff_tree_to_index( git_diff **diff, git_repository *repo, git_tree *old_tree, git_index *index, const git_diff_options *opts);
```

Returns native integer status.

## `git_diff_tree_to_tree`

```c
int git_diff_tree_to_tree( git_diff **diff, git_repository *repo, git_tree *old_tree, git_tree *new_tree, const git_diff_options *opts);
```

Returns native integer status.

## `git_diff_tree_to_workdir`

```c
int git_diff_tree_to_workdir( git_diff **diff, git_repository *repo, git_tree *old_tree, const git_diff_options *opts);
```

Returns native integer status.

## `git_email_create_from_commit`

```c
int git_email_create_from_commit( git_buf *out, git_commit *commit, const git_email_create_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains an mbox email patch. Its `From` header carries the author name and email address; `Date` is an email date with timezone; `Subject` has the form `[PATCH <number>/<total>] <summary>` when numbering is requested. The body carries message text and a Git patch. Unsupported source uses `GIT_ERROR` with `GIT_ERROR_INVALID`.

In a single-commit email, `<number>` and `<total>` both denote the selected patch number.

## `git_error_last`

```c
const git_error * git_error_last(void);
```

Returns `const git_error *`.

Read `klass` and `message` from the returned `git_error` after a failing operation. Diagnostic sentences have no fixed wording.

## `git_error_set_str`

```c
int git_error_set_str(int error_class, const char *string);
```

Returns native integer status.

The caller supplies the error category and diagnostic string.

## `git_filter_list_apply_to_blob`

```c
int git_filter_list_apply_to_blob( git_buf *out, git_filter_list *filters, git_blob *blob);
```

Returns native integer status.

Typed result output: `out`.

The output is a byte-counted git_buf.

## `git_filter_list_apply_to_buffer`

```c
int git_filter_list_apply_to_buffer( git_buf *out, git_filter_list *filters, const char *in, size_t in_len);
```

Returns native integer status.

Typed result output: `out`.

The output is a byte-counted git_buf.

A content-conversion failure is carried by `GIT_ERROR` with `GIT_ERROR_FILTER`.

## `git_filter_list_free`

```c
void git_filter_list_free(git_filter_list *filters);
```

## `git_filter_list_load`

```c
int git_filter_list_load( git_filter_list **filters, git_repository *repo, git_blob *blob, const char *path, git_filter_mode_t mode, uint32_t flags);
```

Returns native integer status.

Typed result output: `filters`.

The mode argument encodes export to the working directory as 0 and import to the object database as 1. The output filter-list pointer can be NULL.

## `git_filter_register`

```c
int git_filter_register( const char *name, git_filter *filter, int priority);
```

Returns native integer status.

## `git_filter_unregister`

```c
int git_filter_unregister(const char *name);
```

Returns native integer status.

## `git_graph_ahead_behind`

```c
int git_graph_ahead_behind( size_t *ahead, size_t *behind, git_repository *repo, const git_oid *local, const git_oid *upstream);
```

Returns native integer status.

Typed result outputs: `ahead`, `behind`.

The two size_t outputs are the ahead and behind commit counts.

## `git_graph_descendant_of`

```c
int git_graph_descendant_of( git_repository *repo, const git_oid *commit, const git_oid *ancestor);
```

Returns 0 for false, 1 for true, or a negative failure status.

## `git_graph_reachable_from_any`

```c
int git_graph_reachable_from_any( git_repository *repo, const git_oid *commit, const git_oid descendant_array[], size_t length);
```

Returns 0 for false, 1 for true, or a negative failure status.

## `git_ignore_add_rule`

```c
int git_ignore_add_rule( git_repository *repo, const char *rules);
```

Returns native integer status.

## `git_ignore_clear_internal_rules`

```c
int git_ignore_clear_internal_rules( git_repository *repo);
```

Returns native integer status.

## `git_ignore_path_is_ignored`

```c
int git_ignore_path_is_ignored( int *ignored, git_repository *repo, const char *path);
```

Returns native integer status.

## `git_index_add`

```c
int git_index_add(git_index *index, const git_index_entry *source_entry);
```

Returns native integer status.

## `git_index_add_all`

```c
int git_index_add_all( git_index *index, const git_strarray *pathspec, unsigned int flags, git_index_matched_path_cb callback, void *payload);
```

Returns native integer status.

The callback receives the path, matched pathspec and caller payload. Callback return 0 selects the path, a positive result omits it, and a negative result is returned as cancellation status.

```c
typedef int (*git_index_matched_path_cb)( const char *path, const char *matched_pathspec, void *payload);
```

## `git_index_add_bypath`

```c
int git_index_add_bypath(git_index *index, const char *path);
```

Returns native integer status.

## `git_index_add_from_buffer`

```c
int git_index_add_from_buffer( git_index *index, const git_index_entry *entry, const void *buffer, size_t len);
```

Returns native integer status.

## `git_index_caps`

```c
int git_index_caps(const git_index *index);
```

Returns an integer capability bit mask.

## `git_index_conflict_add`

```c
int git_index_conflict_add( git_index *index, const git_index_entry *ancestor_entry, const git_index_entry *our_entry, const git_index_entry *their_entry);
```

Returns native integer status.

## `git_index_conflict_cleanup`

```c
int git_index_conflict_cleanup(git_index *index);
```

Returns native integer status.

## `git_index_conflict_get`

```c
int git_index_conflict_get( const git_index_entry **ancestor_out, const git_index_entry **our_out, const git_index_entry **their_out, git_index *index, const char *path);
```

Returns native integer status.

Typed result outputs: `ancestor_out`, `our_out`, `their_out`.

The three entry outputs are ancestor, ours and theirs; an absent side is NULL.

## `git_index_conflict_iterator_free`

```c
void git_index_conflict_iterator_free( git_index_conflict_iterator *iterator);
```

## `git_index_conflict_iterator_new`

```c
int git_index_conflict_iterator_new( git_index_conflict_iterator **iterator_out, git_index *index);
```

Returns native integer status.

Typed result output: `iterator_out`.

## `git_index_conflict_next`

```c
int git_index_conflict_next( const git_index_entry **ancestor_out, const git_index_entry **our_out, const git_index_entry **their_out, git_index_conflict_iterator *iterator);
```

Returns native integer status.

Typed result outputs: `ancestor_out`, `our_out`, `their_out`.

The three entry outputs are ancestor, ours and theirs; an absent side is NULL. `GIT_ITEROVER` denotes exhaustion.

## `git_index_conflict_remove`

```c
int git_index_conflict_remove(git_index *index, const char *path);
```

Returns native integer status.

## `git_index_entry_stage`

```c
int git_index_entry_stage(const git_index_entry *entry);
```

Returns the conflict-stage integer: 0 for an ordinary entry, 1 for ancestor, 2 for ours, 3 for theirs.

## `git_index_entrycount`

```c
size_t git_index_entrycount(const git_index *index);
```

Returns the count as `size_t`.

## `git_index_free`

```c
void git_index_free(git_index *index);
```

## `git_index_get_byindex`

```c
const git_index_entry * git_index_get_byindex( git_index *index, size_t n);
```

Returns `const git_index_entry *`.

The entry index is zero-based.

## `git_index_has_conflicts`

```c
int git_index_has_conflicts(const git_index *index);
```

Returns 0 for false or 1 for true.

## `git_index_iterator_free`

```c
void git_index_iterator_free(git_index_iterator *iterator);
```

## `git_index_iterator_new`

```c
int git_index_iterator_new( git_index_iterator **iterator_out, git_index *index);
```

Returns native integer status.

Typed result output: `iterator_out`.

## `git_index_iterator_next`

```c
int git_index_iterator_next( const git_index_entry **out, git_index_iterator *iterator);
```

Returns native integer status.

Typed result output: `out`.

Each successful call fills an entry pointer; `GIT_ITEROVER` denotes exhaustion.

## `git_index_new`

```c
int git_index_new(git_index **index_out);
```

Returns native integer status.

Typed result output: `index_out`.

## `git_index_open`

```c
int git_index_open( git_index **index_out, const char *index_path);
```

Returns native integer status.

Typed result output: `index_out`.

## `git_index_read`

```c
int git_index_read(git_index *index, int force);
```

Returns native integer status.

## `git_index_read_tree`

```c
int git_index_read_tree(git_index *index, const git_tree *tree);
```

Returns native integer status.

## `git_index_remove_bypath`

```c
int git_index_remove_bypath(git_index *index, const char *path);
```

Returns native integer status.

## `git_index_set_caps`

```c
int git_index_set_caps(git_index *index, int caps);
```

Returns native integer status.

## `git_index_update_all`

```c
int git_index_update_all( git_index *index, const git_strarray *pathspec, git_index_matched_path_cb callback, void *payload);
```

Returns native integer status.

The callback receives the path, matched pathspec and caller payload. Callback return 0 selects the path, a positive result omits it, and a negative result is returned as cancellation status.

```c
typedef int (*git_index_matched_path_cb)( const char *path, const char *matched_pathspec, void *payload);
```

## `git_index_write`

```c
int git_index_write(git_index *index);
```

Returns native integer status.

An unbacked-index refusal uses a negative status with `GIT_ERROR_INDEX`.

## `git_index_write_tree`

```c
int git_index_write_tree(git_oid *out, git_index *index);
```

Returns native integer status.

Typed result output: `out`.

## `git_indexer_append`

```c
int git_indexer_append(git_indexer *idx, const void *data, size_t size, git_indexer_progress *stats);
```

Returns native integer status.

The input is packfile bytes and a byte count; stats receives git_indexer_progress.

## `git_indexer_commit`

```c
int git_indexer_commit(git_indexer *idx, git_indexer_progress *stats);
```

Returns native integer status.

## `git_indexer_free`

```c
void git_indexer_free(git_indexer *idx);
```

## `git_indexer_new`

```c
int git_indexer_new( git_indexer **out, const char *path, git_indexer_options *opts);
```

Returns native integer status.

Typed result output: `out`.

## `git_libnex2_init`

```c
int git_libnex2_init(void);
```

Returns a positive initialization count, or a negative failure status.

## `git_libnex2_opts`

```c
int git_libnex2_opts(int option, ...);
```

Returns native integer status.

For `GIT_OPT_SET_SEARCH_PATH`, the variadic arguments are `git_config_level_t level, const char *path`. The path names the search directory.

## `git_libnex2_shutdown`

```c
int git_libnex2_shutdown(void);
```

Returns the remaining initialization count as an integer.

## `git_mailmap_add_entry`

```c
int git_mailmap_add_entry( git_mailmap *mm, const char *real_name, const char *real_email, const char *replace_name, const char *replace_email);
```

Returns native integer status.

NULL real_name and replace_name pointers represent an omitted replacement name and name restriction, respectively.

## `git_mailmap_free`

```c
void git_mailmap_free(git_mailmap *mm);
```

## `git_mailmap_from_buffer`

```c
int git_mailmap_from_buffer( git_mailmap **out, const char *buf, size_t len);
```

Returns native integer status.

Typed result output: `out`.

## `git_mailmap_from_repository`

```c
int git_mailmap_from_repository( git_mailmap **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_mailmap_resolve`

```c
int git_mailmap_resolve( const char **real_name, const char **real_email, const git_mailmap *mm, const char *name, const char *email);
```

Returns native integer status.

Typed result outputs: `real_name`, `real_email`.

The two output strings carry the resolved name and email address.

## `git_merge`

```c
int git_merge( git_repository *repo, const git_annotated_commit **their_heads, size_t their_heads_len, const git_merge_options *merge_opts, const git_checkout_options *checkout_opts);
```

Returns native integer status.

An uncommitted-change refusal uses `GIT_ECONFLICT` with `GIT_ERROR_MERGE`.

## `git_merge_analysis`

```c
int git_merge_analysis( git_merge_analysis_t *analysis_out, git_merge_preference_t *preference_out, git_repository *repo, const git_annotated_commit **their_heads, size_t their_heads_len);
```

Returns native integer status.

The outputs are merge-analysis and merge-preference bit masks.

## `git_merge_analysis_for_ref`

```c
int git_merge_analysis_for_ref( git_merge_analysis_t *analysis_out, git_merge_preference_t *preference_out, git_repository *repo, git_reference *our_ref, const git_annotated_commit **their_heads, size_t their_heads_len);
```

Returns native integer status.

The outputs are merge-analysis and merge-preference bit masks.

## `git_merge_base`

```c
int git_merge_base( git_oid *out, git_repository *repo, const git_oid *one, const git_oid *two);
```

Returns native integer status.

Typed result output: `out`.

## `git_merge_bases`

```c
int git_merge_bases( git_oidarray *out, git_repository *repo, const git_oid *one, const git_oid *two);
```

Returns native integer status.

Typed result output: `out`.

The output is a `git_oidarray` containing the common-ancestor identities.

## `git_merge_commits`

```c
int git_merge_commits( git_index **out, git_repository *repo, const git_commit *our_commit, const git_commit *their_commit, const git_merge_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The result is a `git_index *` output. A fail-on-conflict refusal uses `GIT_EMERGECONFLICT` with `GIT_ERROR_MERGE`.

## `git_merge_file`

```c
int git_merge_file( git_merge_file_result *out, const git_merge_file_input *ancestor, const git_merge_file_input *ours, const git_merge_file_input *theirs, const git_merge_file_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The result is a `git_merge_file_result` value. The options pointer accepts NULL.

## `git_merge_file_result_free`

```c
void git_merge_file_result_free(git_merge_file_result *result);
```

## `git_merge_trees`

```c
int git_merge_trees( git_index **out, git_repository *repo, const git_tree *ancestor_tree, const git_tree *our_tree, const git_tree *their_tree, const git_merge_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The result is a `git_index *` output.

## `git_message_prettify`

```c
int git_message_prettify(git_buf *out, const char *message, int strip_comments, char comment_char);
```

Returns native integer status.

Typed result output: `out`.

## `git_note_author`

```c
const git_signature * git_note_author(const git_note *note);
```

Returns `const git_signature *`.

## `git_note_commit_create`

```c
int git_note_commit_create( git_oid *notes_commit_out, git_oid *notes_blob_out, git_repository *repo, git_commit *parent, const git_signature *author, const git_signature *committer, const git_oid *oid, const char *note, int allow_note_overwrite);
```

Returns native integer status.

## `git_note_commit_iterator_new`

```c
int git_note_commit_iterator_new( git_note_iterator **out, git_commit *notes_commit);
```

Returns native integer status.

Typed result output: `out`.

## `git_note_commit_read`

```c
int git_note_commit_read( git_note **out, git_repository *repo, git_commit *notes_commit, const git_oid *oid);
```

Returns native integer status.

Typed result output: `out`.

## `git_note_commit_remove`

```c
int git_note_commit_remove( git_oid *notes_commit_out, git_repository *repo, git_commit *notes_commit, const git_signature *author, const git_signature *committer, const git_oid *oid);
```

Returns native integer status.

## `git_note_committer`

```c
const git_signature * git_note_committer(const git_note *note);
```

Returns `const git_signature *`.

## `git_note_create`

```c
int git_note_create( git_oid *out, git_repository *repo, const char *notes_ref, const git_signature *author, const git_signature *committer, const git_oid *oid, const char *note, int force);
```

Returns native integer status.

Typed result output: `out`.

The output is the note blob identity, which `git_note_id` exposes on a retrieved note.

## `git_note_foreach`

```c
int git_note_foreach( git_repository *repo, const char *notes_ref, git_note_foreach_cb note_cb, void *payload);
```

Returns native integer status.

The callback receives the note blob identity, annotated object identity and caller payload.

```c
typedef int (*git_note_foreach_cb)( const git_oid *blob_id, const git_oid *annotated_object_id, void *payload);
```

## `git_note_free`

```c
void git_note_free(git_note *note);
```

## `git_note_id`

```c
const git_oid * git_note_id(const git_note *note);
```

Returns `const git_oid *`.

## `git_note_iterator_free`

```c
void git_note_iterator_free(git_note_iterator *it);
```

## `git_note_message`

```c
const char * git_note_message(const git_note *note);
```

Returns `const char *`.

## `git_note_next`

```c
int git_note_next( git_oid *note_id, git_oid *annotated_id, git_note_iterator *it);
```

Returns native integer status.

The outputs carry the note blob identity and annotated object identity; `GIT_ITEROVER` denotes exhaustion.

## `git_note_read`

```c
int git_note_read( git_note **out, git_repository *repo, const char *notes_ref, const git_oid *oid);
```

Returns native integer status.

Typed result output: `out`.

## `git_note_remove`

```c
int git_note_remove( git_repository *repo, const char *notes_ref, const git_signature *author, const git_signature *committer, const git_oid *oid);
```

Returns native integer status.

## `git_object_free`

```c
void git_object_free(git_object *object);
```

## `git_object_id`

```c
const git_oid * git_object_id(const git_object *obj);
```

Returns `const git_oid *`.

## `git_object_id_from_buffer`

```c
int git_object_id_from_buffer( git_oid *oid_out, const void *buf, size_t len, const git_object_id_options *opts);
```

Returns native integer status.

Typed result output: `oid_out`.

The output identity is a `git_oid` value.

## `git_object_lookup`

```c
int git_object_lookup( git_object **object, git_repository *repo, const git_oid *id, git_object_t type);
```

Returns native integer status.

Typed result output: `object`.

## `git_object_lookup_prefix`

```c
int git_object_lookup_prefix( git_object **object_out, git_repository *repo, const git_oid *id, size_t len, git_object_t type);
```

Returns native integer status.

Typed result output: `object_out`.

## `git_object_peel`

```c
int git_object_peel( git_object **peeled, const git_object *object, git_object_t target_type);
```

Returns native integer status.

A failed tag peel uses `GIT_EPEEL` with `GIT_ERROR_OBJECT`; an incompatible direct-object conversion uses `GIT_EINVALIDSPEC` with `GIT_ERROR_OBJECT`.

## `git_object_short_id`

```c
int git_object_short_id(git_buf *out, const git_object *obj);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains the abbreviated hexadecimal identity.

## `git_object_type`

```c
git_object_t git_object_type(const git_object *obj);
```

Returns a `git_object_t` value.

## `git_odb_add_backend`

```c
int git_odb_add_backend(git_odb *odb, git_odb_backend *backend, int priority);
```

Returns native integer status.

## `git_odb_add_disk_alternate`

```c
int git_odb_add_disk_alternate(git_odb *odb, const char *path);
```

Returns native integer status.

## `git_odb_backend_data_alloc`

```c
void * git_odb_backend_data_alloc(git_odb_backend *backend, size_t len);
```

Returns `void *`.

## `git_odb_free`

```c
void git_odb_free(git_odb *db);
```

## `git_odb_hash`

```c
int git_odb_hash( git_oid *oid, const void *data, size_t len, git_object_t object_type);
```

Returns native integer status.

Typed result output: `oid`.

The output identity is a `git_oid` value.

## `git_odb_init_backend`

```c
int git_odb_init_backend( git_odb_backend *backend, unsigned int version);
```

Returns native integer status.

## `git_odb_new`

```c
int git_odb_new(git_odb **odb);
```

Returns native integer status.

Typed result output: `odb`.

## `git_odb_object_data`

```c
const void * git_odb_object_data(git_odb_object *object);
```

Returns `const void *`.

Returns the raw object-content pointer. Read the byte count with `git_odb_object_size`.

## `git_odb_object_free`

```c
void git_odb_object_free(git_odb_object *object);
```

## `git_odb_object_size`

```c
size_t git_odb_object_size(git_odb_object *object);
```

Returns the count as `size_t`.

Returns the object-content byte count.

## `git_odb_object_type`

```c
git_object_t git_odb_object_type(git_odb_object *object);
```

Returns a `git_object_t` value.

## `git_odb_open`

```c
int git_odb_open(git_odb **odb_out, const char *objects_dir);
```

Returns native integer status.

Typed result output: `odb_out`.

## `git_odb_read`

```c
int git_odb_read(git_odb_object **obj, git_odb *db, const git_oid *id);
```

Returns native integer status.

Typed result output: `obj`.

The object output exposes kind, data pointer and byte count through `git_odb_object_type`, `git_odb_object_data` and `git_odb_object_size`.

## `git_odb_refresh`

```c
int git_odb_refresh(git_odb *db);
```

Returns native integer status.

## `git_odb_write`

```c
int git_odb_write(git_oid *out, git_odb *odb, const void *data, size_t len, git_object_t type);
```

Returns native integer status.

Typed result output: `out`.

The output identity is a `git_oid` value.

## `git_oid_cpy`

```c
int git_oid_cpy(git_oid *out, const git_oid *src);
```

Returns native integer status.

Typed result output: `out`.

## `git_oid_equal`

```c
int git_oid_equal(const git_oid *a, const git_oid *b);
```

Returns 0 for false or 1 for true.

## `git_oid_from_string`

```c
int git_oid_from_string( git_oid *out, const char *str, git_oid_t type);
```

Returns native integer status.

Typed result output: `out`.

The input string carries a hexadecimal object identity.

## `git_oid_fromstr`

```c
int git_oid_fromstr(git_oid *out, const char *str);
```

Returns native integer status.

Typed result output: `out`.

The input string carries a hexadecimal object identity.

## `git_oid_tostr`

```c
char * git_oid_tostr(char *out, size_t n, const git_oid *id);
```

Returns the supplied output buffer. It contains a NUL-terminated lowercase hexadecimal identity.

Typed result output: `out`.

A full SHA-1 text identity uses 40 hexadecimal characters; a full SHA-256 text identity uses 64.

## `git_oidarray_dispose`

```c
void git_oidarray_dispose(git_oidarray *array);
```

## `git_packbuilder_free`

```c
void git_packbuilder_free(git_packbuilder *pb);
```

## `git_packbuilder_insert`

```c
int git_packbuilder_insert(git_packbuilder *pb, const git_oid *id, const char *name);
```

Returns native integer status.

## `git_packbuilder_new`

```c
int git_packbuilder_new(git_packbuilder **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_packbuilder_write_buf`

```c
int git_packbuilder_write_buf(git_buf *buf, git_packbuilder *pb);
```

Returns native integer status.

The output is a byte-counted Git packfile.

## `git_patch_free`

```c
void git_patch_free(git_patch *patch);
```

## `git_patch_from_blobs`

```c
int git_patch_from_blobs( git_patch **out, const git_blob *old_blob, const char *old_as_path, const git_blob *new_blob, const char *new_as_path, const git_diff_options *opts);
```

Returns native integer status.

Typed result output: `out`.

## `git_patch_from_buffers`

```c
int git_patch_from_buffers( git_patch **out, const void *old_buffer, size_t old_len, const char *old_as_path, const void *new_buffer, size_t new_len, const char *new_as_path, const git_diff_options *opts);
```

Returns native integer status.

Typed result output: `out`.

## `git_patch_from_diff`

```c
int git_patch_from_diff( git_patch **out, git_diff *diff, size_t idx);
```

Returns native integer status.

Typed result output: `out`.

The delta index is zero-based.

## `git_patch_get_delta`

```c
const git_diff_delta * git_patch_get_delta(const git_patch *patch);
```

Returns `const git_diff_delta *`.

Returns the patch delta description.

## `git_patch_get_hunk`

```c
int git_patch_get_hunk( const git_diff_hunk **out, size_t *lines_in_hunk, git_patch *patch, size_t hunk_idx);
```

Returns native integer status.

Typed result outputs: `out`, `lines_in_hunk`.

The hunk index is zero-based. Outputs are a `git_diff_hunk` pointer and the number of lines in that hunk. An unavailable index uses `GIT_ENOTFOUND`.

## `git_patch_get_line_in_hunk`

```c
int git_patch_get_line_in_hunk( const git_diff_line **out, git_patch *patch, size_t hunk_idx, size_t line_of_hunk);
```

Returns native integer status.

Typed result output: `out`.

Hunk and line indices are zero-based. The output is a `git_diff_line` pointer. An unavailable index uses `GIT_ENOTFOUND`.

## `git_patch_line_stats`

```c
int git_patch_line_stats( size_t *total_context, size_t *total_additions, size_t *total_deletions, const git_patch *patch);
```

Returns native integer status.

Typed result outputs: `total_context`, `total_additions`, `total_deletions`.

The outputs are context, added and deleted line counts, each a `size_t`.

## `git_patch_num_hunks`

```c
size_t git_patch_num_hunks(const git_patch *patch);
```

Returns the count as `size_t`.

## `git_patch_to_buf`

```c
int git_patch_to_buf( git_buf *out, git_patch *patch);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains the Git patch bytes.

## `git_pathspec_free`

```c
void git_pathspec_free(git_pathspec *ps);
```

## `git_pathspec_match_diff`

```c
int git_pathspec_match_diff( git_pathspec_match_list **out, git_diff *diff, uint32_t flags, git_pathspec *ps);
```

Returns native integer status.

Typed result output: `out`.

## `git_pathspec_match_index`

```c
int git_pathspec_match_index( git_pathspec_match_list **out, git_index *index, uint32_t flags, git_pathspec *ps);
```

Returns native integer status.

Typed result output: `out`.

## `git_pathspec_match_list_diff_entry`

```c
const git_diff_delta * git_pathspec_match_list_diff_entry( const git_pathspec_match_list *m, size_t pos);
```

Returns `const git_diff_delta *`.

## `git_pathspec_match_list_entry`

```c
const char * git_pathspec_match_list_entry( const git_pathspec_match_list *m, size_t pos);
```

Returns `const char *`.

## `git_pathspec_match_list_entrycount`

```c
size_t git_pathspec_match_list_entrycount( const git_pathspec_match_list *m);
```

Returns the count as `size_t`.

## `git_pathspec_match_list_failed_entry`

```c
const char * git_pathspec_match_list_failed_entry( const git_pathspec_match_list *m, size_t pos);
```

Returns `const char *`.

## `git_pathspec_match_list_failed_entrycount`

```c
size_t git_pathspec_match_list_failed_entrycount( const git_pathspec_match_list *m);
```

Returns the count as `size_t`.

## `git_pathspec_match_list_free`

```c
void git_pathspec_match_list_free(git_pathspec_match_list *m);
```

## `git_pathspec_match_tree`

```c
int git_pathspec_match_tree( git_pathspec_match_list **out, git_tree *tree, uint32_t flags, git_pathspec *ps);
```

Returns native integer status.

Typed result output: `out`.

## `git_pathspec_match_workdir`

```c
int git_pathspec_match_workdir( git_pathspec_match_list **out, git_repository *repo, uint32_t flags, git_pathspec *ps);
```

Returns native integer status.

Typed result output: `out`.

A missing-working-directory refusal uses `GIT_EBAREREPO` with `GIT_ERROR_REPOSITORY`.

## `git_pathspec_matches_path`

```c
int git_pathspec_matches_path( const git_pathspec *ps, uint32_t flags, const char *path);
```

Returns 0 for false or 1 for true.

The flags argument uses mask value 4 to select literal matching.

## `git_pathspec_new`

```c
int git_pathspec_new( git_pathspec **out, const git_strarray *pathspec);
```

Returns native integer status.

Typed result output: `out`.

## `git_rebase_abort`

```c
int git_rebase_abort(git_rebase *rebase);
```

Returns native integer status.

## `git_rebase_commit`

```c
int git_rebase_commit( git_oid *id, git_rebase *rebase, const git_signature *author, const git_signature *committer, const char *message_encoding, const char *message);
```

Returns native integer status.

The author, encoding and message pointers accept NULL. The output is the created commit identity.

## `git_rebase_finish`

```c
int git_rebase_finish( git_rebase *rebase, const git_signature *signature);
```

Returns native integer status.

## `git_rebase_free`

```c
void git_rebase_free(git_rebase *rebase);
```

## `git_rebase_init`

```c
int git_rebase_init( git_rebase **out, git_repository *repo, const git_annotated_commit *branch, const git_annotated_commit *upstream, const git_annotated_commit *onto, const git_rebase_options *opts);
```

Returns native integer status.

Typed result output: `out`.

NULL upstream and onto pointers represent omitted upstream and target commits, respectively.

## `git_rebase_inmemory_index`

```c
int git_rebase_inmemory_index( git_index **index, git_rebase *rebase);
```

Returns native integer status.

The output is an editable `git_index *`.

## `git_rebase_next`

```c
int git_rebase_next( git_rebase_operation **operation, git_rebase *rebase);
```

Returns native integer status.

The output is an operation pointer; `GIT_ITEROVER` denotes exhaustion.

## `git_rebase_open`

```c
int git_rebase_open( git_rebase **out, git_repository *repo, const git_rebase_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The options pointer accepts NULL to select default options.

## `git_rebase_operation_byindex`

```c
git_rebase_operation * git_rebase_operation_byindex( git_rebase *rebase, size_t idx);
```

Returns `git_rebase_operation *`.

The operation index is zero-based.

## `git_rebase_operation_current`

```c
size_t git_rebase_operation_current(git_rebase *rebase);
```

Returns the count as `size_t`.

Returns the current zero-based operation index as `size_t`.

## `git_rebase_operation_entrycount`

```c
size_t git_rebase_operation_entrycount(git_rebase *rebase);
```

Returns the count as `size_t`.

## `git_reference_create`

```c
int git_reference_create( git_reference **out, git_repository *repo, const char *name, const git_oid *id, int force, const char *log_message);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_create_matching`

```c
int git_reference_create_matching( git_reference **out, git_repository *repo, const char *name, const git_oid *id, int force, const git_oid *current_id, const char *log_message);
```

Returns native integer status.

Typed result output: `out`.

`current_id` carries the expected current object identity.

## `git_reference_delete`

```c
int git_reference_delete(git_reference *ref);
```

Returns native integer status.

## `git_reference_ensure_log`

```c
int git_reference_ensure_log(git_repository *repo, const char *refname);
```

Returns native integer status.

## `git_reference_free`

```c
void git_reference_free(git_reference *ref);
```

## `git_reference_has_log`

```c
int git_reference_has_log(git_repository *repo, const char *refname);
```

Returns 0 for false, 1 for true, or a negative failure status.

## `git_reference_iterator_free`

```c
void git_reference_iterator_free(git_reference_iterator *iter);
```

## `git_reference_iterator_new`

```c
int git_reference_iterator_new( git_reference_iterator **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_lookup`

```c
int git_reference_lookup(git_reference **out, git_repository *repo, const char *name);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_name`

```c
const char * git_reference_name(const git_reference *ref);
```

Returns `const char *`.

Returns the full reference name.

## `git_reference_name_to_id`

```c
int git_reference_name_to_id( git_oid *out, git_repository *repo, const char *name);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_next`

```c
int git_reference_next( git_reference **out, git_reference_iterator *iter);
```

Returns native integer status.

Typed result output: `out`.

Each successful call fills the reference pointer; `GIT_ITEROVER` denotes exhaustion.

## `git_reference_peel`

```c
int git_reference_peel( git_object **out, const git_reference *ref, git_object_t type);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_rename`

```c
int git_reference_rename( git_reference **new_ref, git_reference *ref, const char *new_name, int force, const char *log_message);
```

Returns native integer status.

Typed result output: `new_ref`.

## `git_reference_resolve`

```c
int git_reference_resolve( git_reference **out, const git_reference *ref);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_set_target`

```c
int git_reference_set_target( git_reference **out, git_reference *ref, const git_oid *id, const char *log_message);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_symbolic_create`

```c
int git_reference_symbolic_create( git_reference **out, git_repository *repo, const char *name, const char *target, int force, const char *log_message);
```

Returns native integer status.

Typed result output: `out`.

## `git_reference_symbolic_create_matching`

```c
int git_reference_symbolic_create_matching( git_reference **out, git_repository *repo, const char *name, const char *target, int force, const char *current_value, const char *log_message);
```

Returns native integer status.

Typed result output: `out`.

`current_value` carries the expected symbolic target name.

## `git_reference_symbolic_target`

```c
const char * git_reference_symbolic_target(const git_reference *ref);
```

Returns `const char *`.

Returns the symbolic target reference name.

## `git_reference_target`

```c
const git_oid * git_reference_target(const git_reference *ref);
```

Returns `const git_oid *`.

Returns a pointer to the direct reference object identity.

## `git_reference_type`

```c
git_reference_t git_reference_type(const git_reference *ref);
```

Returns a `git_reference_t` value.

## `git_reflog_append`

```c
int git_reflog_append(git_reflog *reflog, const git_oid *id, const git_signature *committer, const char *msg);
```

Returns native integer status.

## `git_reflog_drop`

```c
int git_reflog_drop( git_reflog *reflog, size_t idx, int rewrite_previous_entry);
```

Returns native integer status.

## `git_reflog_entry_byindex`

```c
const git_reflog_entry * git_reflog_entry_byindex(const git_reflog *reflog, size_t idx);
```

Returns `const git_reflog_entry *`.

The entry index is zero-based.

## `git_reflog_entry_committer`

```c
const git_signature * git_reflog_entry_committer(const git_reflog_entry *entry);
```

Returns `const git_signature *`.

## `git_reflog_entry_id_new`

```c
const git_oid * git_reflog_entry_id_new(const git_reflog_entry *entry);
```

Returns `const git_oid *`.

## `git_reflog_entry_id_old`

```c
const git_oid * git_reflog_entry_id_old(const git_reflog_entry *entry);
```

Returns `const git_oid *`.

## `git_reflog_entry_message`

```c
const char * git_reflog_entry_message(const git_reflog_entry *entry);
```

Returns `const char *`.

Returns the entry description text.

## `git_reflog_entrycount`

```c
size_t git_reflog_entrycount(git_reflog *reflog);
```

Returns the count as `size_t`.

## `git_reflog_free`

```c
void git_reflog_free(git_reflog *reflog);
```

## `git_reflog_read`

```c
int git_reflog_read(git_reflog **out, git_repository *repo, const char *name);
```

Returns native integer status.

Typed result output: `out`.

## `git_reflog_write`

```c
int git_reflog_write(git_reflog *reflog);
```

Returns native integer status.

## `git_refspec_direction`

```c
git_direction git_refspec_direction(const git_refspec *spec);
```

Returns a `git_direction` value.

## `git_refspec_dst`

```c
const char * git_refspec_dst(const git_refspec *refspec);
```

Returns `const char *`.

Returns destination reference-pattern text, or NULL.

## `git_refspec_dst_matches`

```c
int git_refspec_dst_matches(const git_refspec *refspec, const char *refname);
```

Returns 0 for false or 1 for true.

## `git_refspec_force`

```c
int git_refspec_force(const git_refspec *refspec);
```

Returns 0 for false or 1 for true.

## `git_refspec_free`

```c
void git_refspec_free(git_refspec *refspec);
```

## `git_refspec_parse`

```c
int git_refspec_parse(git_refspec **refspec, const char *input, int is_fetch);
```

Returns native integer status.

`is_fetch` is 1 for fetch and 0 for push. Refspec text has the form `<source>:<destination>`, with a leading `+` as the force marker. Destination-less text is `<source>`; source-less text is `:<destination>`. A wildcard is written `*`.

## `git_refspec_rtransform`

```c
int git_refspec_rtransform(git_buf *out, const git_refspec *spec, const char *name);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains the translated source name.

## `git_refspec_src`

```c
const char * git_refspec_src(const git_refspec *refspec);
```

Returns `const char *`.

Returns source reference-pattern text.

## `git_refspec_src_matches`

```c
int git_refspec_src_matches(const git_refspec *refspec, const char *refname);
```

Returns 0 for false or 1 for true.

## `git_refspec_transform`

```c
int git_refspec_transform(git_buf *out, const git_refspec *spec, const char *name);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains the translated destination name.

## `git_remote_add_push`

```c
int git_remote_add_push(git_repository *repo, const char *remote, const char *refspec);
```

Returns native integer status.

## `git_remote_connect`

```c
int git_remote_connect( git_remote *remote, git_direction direction, const git_remote_callbacks *callbacks, const git_proxy_options *proxy_opts, const git_strarray *custom_headers);
```

Returns native integer status.

The callback, proxy and custom-header pointers accept NULL.

`GIT_ERROR` with `GIT_ERROR_NET` denotes a source-format failure; `GIT_ENOTSUPPORTED` denotes an unsupported remote operation. A filesystem-access failure uses a negative status with `GIT_ERROR_OS`.

## `git_remote_create`

```c
int git_remote_create( git_remote **out, git_repository *repo, const char *name, const char *url);
```

Returns native integer status.

Typed result output: `out`.

The URL argument carries a local filesystem location or a URL using git:// or http://.

## `git_remote_create_anonymous`

```c
int git_remote_create_anonymous( git_remote **out, git_repository *repo, const char *url);
```

Returns native integer status.

Typed result output: `out`.

The URL argument carries a local filesystem location or a URL using git:// or http://.

## `git_remote_default_branch`

```c
int git_remote_default_branch(git_buf *out, git_remote *remote);
```

Returns native integer status.

Typed result output: `out`.

The output buffer carries the full default-branch reference name.

## `git_remote_delete`

```c
int git_remote_delete(git_repository *repo, const char *name);
```

Returns native integer status.

## `git_remote_disconnect`

```c
int git_remote_disconnect(git_remote *remote);
```

Returns native integer status.

## `git_remote_fetch`

```c
int git_remote_fetch( git_remote *remote, const git_strarray *refspecs, const git_fetch_options *opts, const char *reflog_message);
```

Returns native integer status.

The refspec-array pointer accepts NULL. The options pointer and reflog-message pointer accept NULL.

The missing-object diagnostic has category `GIT_ERROR_ODB` in `git_error.klass` and carries the full hexadecimal object identity in `git_error.message`.

`GIT_ERROR` with `GIT_ERROR_NET` denotes object-format incompatibility. `GIT_ENOTSUPPORTED` with `GIT_ERROR_NET` denotes an unsupported fetch. `GIT_EUSER` denotes transfer cancellation.

## `git_remote_free`

```c
void git_remote_free(git_remote *remote);
```

## `git_remote_get_refspec`

```c
const git_refspec * git_remote_get_refspec(const git_remote *remote, size_t n);
```

Returns `const git_refspec *`.

## `git_remote_list`

```c
int git_remote_list(git_strarray *out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_remote_lookup`

```c
int git_remote_lookup( git_remote **out, git_repository *repo, const char *name);
```

Returns native integer status.

Typed result output: `out`.

## `git_remote_ls`

```c
int git_remote_ls( const git_remote_head ***out, size_t *size, git_remote *remote);
```

Returns native integer status.

Typed result outputs: `out`, `size`.

The outputs carry an array of `const git_remote_head *` pointers and its entry count.

## `git_remote_name`

```c
const char * git_remote_name(const git_remote *remote);
```

Returns `const char *`.

Returns the remote name string, or NULL.

## `git_remote_oid_type`

```c
int git_remote_oid_type(git_oid_t *out, git_remote *remote);
```

Returns native integer status.

Typed result output: `out`.

The output is a `git_oid_t` format enum.

## `git_remote_push`

```c
int git_remote_push( git_remote *remote, const git_strarray *refspecs, const git_push_options *opts);
```

Returns native integer status.

Individual destination results arrive through `callbacks.push_update_reference`.

## `git_remote_pushurl`

```c
const char * git_remote_pushurl(const git_remote *remote);
```

Returns `const char *`.

Returns the push URL string, or NULL.

## `git_remote_refspec_count`

```c
size_t git_remote_refspec_count(const git_remote *remote);
```

Returns the count as `size_t`.

## `git_remote_rename`

```c
int git_remote_rename( git_strarray *problems, git_repository *repo, const char *name, const char *new_name);
```

Returns native integer status.

The output string array carries reference mappings that could not be renamed.

## `git_remote_set_pushurl`

```c
int git_remote_set_pushurl(git_repository *repo, const char *remote, const char *url);
```

Returns native integer status.

## `git_remote_stats`

```c
const git_indexer_progress * git_remote_stats(git_remote *remote);
```

Returns `const git_indexer_progress *`.

Returns a `const git_indexer_progress *` containing transfer statistics.

## `git_remote_stop`

```c
int git_remote_stop(git_remote *remote);
```

Returns native integer status.

## `git_remote_url`

```c
const char * git_remote_url(const git_remote *remote);
```

Returns `const char *`.

## `git_repository_config`

```c
int git_repository_config( git_config **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_repository_discover`

```c
int git_repository_discover( git_buf *out, const char *start_path, int across_fs, const char *ceiling_dirs);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains the discovered repository directory pathname.

Not found uses `GIT_ENOTFOUND` with `GIT_ERROR_REPOSITORY`.

## `git_repository_free`

```c
void git_repository_free(git_repository *repo);
```

## `git_repository_head`

```c
int git_repository_head(git_reference **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_repository_head_detached`

```c
int git_repository_head_detached(git_repository *repo);
```

Returns 0 for false, 1 for true, or a negative failure status.

## `git_repository_head_unborn`

```c
int git_repository_head_unborn(git_repository *repo);
```

Returns 0 for false, 1 for true, or a negative failure status.

## `git_repository_index`

```c
int git_repository_index(git_index **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

The repository index is `index` in its repository metadata directory and uses the Git index format.

## `git_repository_init`

```c
int git_repository_init( git_repository **out, const char *path, unsigned is_bare);
```

Returns native integer status.

Typed result output: `out`.

## `git_repository_init_ext`

```c
int git_repository_init_ext( git_repository **out, const char *repo_path, git_repository_init_options *opts);
```

Returns native integer status.

Typed result output: `out`.

Prohibited reinitialization uses `GIT_EEXISTS` with `GIT_ERROR_REPOSITORY`.

## `git_repository_is_bare`

```c
int git_repository_is_bare(const git_repository *repo);
```

Returns 0 for false or 1 for true.

## `git_repository_is_shallow`

```c
int git_repository_is_shallow(git_repository *repo);
```

Returns 0 for false or 1 for true.

## `git_repository_odb`

```c
int git_repository_odb(git_odb **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_repository_oid_type`

```c
git_oid_t git_repository_oid_type(git_repository *repo);
```

Returns a `git_oid_t` value.

## `git_repository_open`

```c
int git_repository_open(git_repository **out, const char *path);
```

Returns native integer status.

Typed result output: `out`.

The path names a repository or working directory. Not found uses `GIT_ENOTFOUND` with `GIT_ERROR_REPOSITORY`; unsupported repository format uses `GIT_ERROR` with that category.

## `git_repository_open_ext`

```c
int git_repository_open_ext( git_repository **out, const char *path, unsigned int flags, const char *ceiling_dirs);
```

Returns native integer status.

Typed result output: `out`.

## `git_repository_open_from_worktree`

```c
int git_repository_open_from_worktree( git_repository **out, git_worktree *wt);
```

Returns native integer status.

Typed result output: `out`.

## `git_repository_path`

```c
const char * git_repository_path(const git_repository *repo);
```

Returns `const char *`.

Returns the repository metadata directory pathname.

## `git_repository_set_head`

```c
int git_repository_set_head( git_repository *repo, const char *refname);
```

Returns native integer status.

## `git_repository_set_head_detached`

```c
int git_repository_set_head_detached( git_repository *repo, const git_oid *committish);
```

Returns native integer status.

## `git_repository_state`

```c
int git_repository_state(git_repository *repo);
```

Returns the repository-state integer encoding.

## `git_repository_state_cleanup`

```c
int git_repository_state_cleanup(git_repository *repo);
```

Returns native integer status.

## `git_repository_workdir`

```c
const char * git_repository_workdir(const git_repository *repo);
```

Returns `const char *`.

Returns the working-directory pathname, or NULL for no working directory.

## `git_reset`

```c
int git_reset( git_repository *repo, const git_object *target, git_reset_t reset_type, const git_checkout_options *checkout_opts);
```

Returns native integer status.

## `git_reset_default`

```c
int git_reset_default( git_repository *repo, const git_object *target, const git_strarray* pathspecs);
```

Returns native integer status.

A NULL target represents an omitted target commit.

## `git_revert`

```c
int git_revert( git_repository *repo, git_commit *commit, const git_revert_options *given_opts);
```

Returns native integer status.

The options pointer accepts NULL to select default options.

## `git_revert_commit`

```c
int git_revert_commit( git_index **out, git_repository *repo, git_commit *revert_commit, git_commit *our_commit, unsigned int mainline, const git_merge_options *merge_options);
```

Returns native integer status.

Typed result output: `out`.

## `git_revparse`

```c
int git_revparse( git_revspec *revspec, git_repository *repo, const char *spec);
```

Returns native integer status.

The output is `git_revspec`, with object pointers `from` and `to` and integer `flags`.

The specification argument is Git revision-expression text.

## `git_revparse_ext`

```c
int git_revparse_ext( git_object **object_out, git_reference **reference_out, git_repository *repo, const char *spec);
```

Returns native integer status.

The outputs are an object pointer and an associated reference pointer, which can be NULL.

The specification argument is Git revision-expression text.

When the expression denotes a branch or HEAD, the reference output carries the associated reference; otherwise it is NULL.

## `git_revparse_single`

```c
int git_revparse_single( git_object **out, git_repository *repo, const char *spec);
```

Returns native integer status.

Typed result output: `out`.

The output is an object pointer.

The specification argument is Git revision-expression text.

## `git_revwalk_free`

```c
void git_revwalk_free(git_revwalk *walk);
```

## `git_revwalk_hide`

```c
int git_revwalk_hide(git_revwalk *walk, const git_oid *commit_id);
```

Returns native integer status.

## `git_revwalk_new`

```c
int git_revwalk_new(git_revwalk **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_revwalk_next`

```c
int git_revwalk_next(git_oid *out, git_revwalk *walk);
```

Returns native integer status.

Typed result output: `out`.

Each successful call fills an object identity; `GIT_ITEROVER` denotes exhaustion.

## `git_revwalk_pathspec`

```c
int git_revwalk_pathspec(git_revwalk *walk, git_pathspec *pathspec);
```

Returns native integer status.

## `git_revwalk_push`

```c
int git_revwalk_push(git_revwalk *walk, const git_oid *id);
```

Returns native integer status.

## `git_revwalk_push_ref`

```c
int git_revwalk_push_ref(git_revwalk *walk, const char *refname);
```

Returns native integer status.

## `git_revwalk_simplify_first_parent`

```c
int git_revwalk_simplify_first_parent(git_revwalk *walk);
```

Returns native integer status.

## `git_revwalk_sorting`

```c
int git_revwalk_sorting(git_revwalk *walk, unsigned int sort_mode);
```

Returns native integer status.

## `git_signature_free`

```c
void git_signature_free(git_signature *sig);
```

## `git_signature_new`

```c
int git_signature_new( git_signature **out, const char *name, const char *email, git_time_t time, int offset);
```

Returns native integer status.

Typed result output: `out`.

## `git_stash_apply`

```c
int git_stash_apply( git_repository *repo, size_t index, const git_stash_apply_options *options);
```

Returns native integer status.

The stash selection is a zero-based index; the options pointer accepts NULL.

## `git_stash_drop`

```c
int git_stash_drop( git_repository *repo, size_t index);
```

Returns native integer status.

The stash selection is a zero-based index.

## `git_stash_foreach`

```c
int git_stash_foreach( git_repository *repo, git_stash_cb callback, void *payload);
```

Returns native integer status.

The callback receives a zero-based stash index, description string, identity pointer and caller payload.

```c
typedef int (*git_stash_cb)( size_t index, const char *message, const git_oid *stash_id, void *payload);
```

## `git_stash_pop`

```c
int git_stash_pop( git_repository *repo, size_t index, const git_stash_apply_options *options);
```

Returns native integer status.

The stash selection is a zero-based index; the options pointer accepts NULL.

## `git_stash_save`

```c
int git_stash_save( git_oid *out, git_repository *repo, const git_signature *stasher, const char *message, uint32_t flags);
```

Returns native integer status.

Typed result output: `out`.

The unchanged outcome uses GIT_ENOTFOUND.

## `git_stash_save_with_opts`

```c
int git_stash_save_with_opts( git_oid *out, git_repository *repo, const git_stash_save_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The unchanged outcome uses GIT_ENOTFOUND.

## `git_status_byindex`

```c
const git_status_entry * git_status_byindex( git_status_list *statuslist, size_t idx);
```

Returns `const git_status_entry *`.

The entry index is zero-based; the return value is a `git_status_entry` pointer.

## `git_status_file`

```c
int git_status_file( unsigned int *status_flags, git_repository *repo, const char *path);
```

Returns native integer status.

The output is a status bit mask.

## `git_status_list_entrycount`

```c
size_t git_status_list_entrycount( git_status_list *statuslist);
```

Returns the count as `size_t`.

## `git_status_list_free`

```c
void git_status_list_free( git_status_list *statuslist);
```

## `git_status_list_new`

```c
int git_status_list_new( git_status_list **out, git_repository *repo, const git_status_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The options pointer accepts NULL to select defaults.

## `git_strarray_dispose`

```c
void git_strarray_dispose(git_strarray *array);
```

## `git_submodule_add_finalize`

```c
int git_submodule_add_finalize(git_submodule *submodule);
```

Returns native integer status.

## `git_submodule_add_setup`

```c
int git_submodule_add_setup( git_submodule **out, git_repository *repo, const char *url, const char *path, int use_gitlink);
```

Returns native integer status.

Typed result output: `out`.

The recorded submodule name is the supplied path.

## `git_submodule_branch`

```c
const char * git_submodule_branch(git_submodule *submodule);
```

Returns `const char *`.

Returns the configured branch name, or NULL.

## `git_submodule_clone`

```c
int git_submodule_clone( git_repository **out, git_submodule *submodule, const git_submodule_update_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The options pointer accepts NULL to select default options.

## `git_submodule_foreach`

```c
int git_submodule_foreach( git_repository *repo, git_submodule_cb callback, void *payload);
```

Returns native integer status.

```c
typedef int (*git_submodule_cb)( git_submodule *sm, const char *name, void *payload);
```

## `git_submodule_free`

```c
void git_submodule_free(git_submodule *submodule);
```

## `git_submodule_head_id`

```c
const git_oid * git_submodule_head_id(git_submodule *submodule);
```

Returns `const git_oid *`.

Returns the HEAD-recorded submodule commit identity, or NULL.

## `git_submodule_index_id`

```c
const git_oid * git_submodule_index_id(git_submodule *submodule);
```

Returns `const git_oid *`.

Returns the index-recorded submodule commit identity, or NULL.

## `git_submodule_init`

```c
int git_submodule_init(git_submodule *submodule, int overwrite);
```

Returns native integer status.

## `git_submodule_location`

```c
int git_submodule_location( unsigned int *location_status, git_submodule *submodule);
```

Returns native integer status.

The output is a submodule-presence bit mask.

## `git_submodule_lookup`

```c
int git_submodule_lookup( git_submodule **out, git_repository *repo, const char *name);
```

Returns native integer status.

Typed result output: `out`.

## `git_submodule_name`

```c
const char * git_submodule_name(git_submodule *submodule);
```

Returns `const char *`.

## `git_submodule_open`

```c
int git_submodule_open( git_repository **repo, git_submodule *submodule);
```

Returns native integer status.

## `git_submodule_path`

```c
const char * git_submodule_path(git_submodule *submodule);
```

Returns `const char *`.

## `git_submodule_reload`

```c
int git_submodule_reload(git_submodule *submodule, int force);
```

Returns native integer status.

## `git_submodule_resolve_url`

```c
int git_submodule_resolve_url(git_buf *out, git_repository *repo, const char *url);
```

Returns native integer status.

Typed result output: `out`.

The output buffer contains the resolved URL or filesystem location.

## `git_submodule_set_url`

```c
int git_submodule_set_url(git_repository *repo, const char *name, const char *url);
```

Returns native integer status.

## `git_submodule_status`

```c
int git_submodule_status( unsigned int *status, git_repository *repo, const char *name, git_submodule_ignore_t ignore);
```

Returns native integer status.

The output is a submodule-status bit mask.

## `git_submodule_sync`

```c
int git_submodule_sync(git_submodule *submodule);
```

Returns native integer status.

## `git_submodule_update`

```c
int git_submodule_update(git_submodule *submodule, int init, git_submodule_update_options *options);
```

Returns native integer status.

## `git_submodule_url`

```c
const char * git_submodule_url(git_submodule *submodule);
```

Returns `const char *`.

Returns the configured URL, or NULL.

## `git_submodule_wd_id`

```c
const git_oid * git_submodule_wd_id(git_submodule *submodule);
```

Returns `const git_oid *`.

Returns the checked-out submodule commit identity, or NULL.

## `git_tag_create`

```c
int git_tag_create( git_oid *oid, git_repository *repo, const char *tag_name, const git_object *target, const git_signature *tagger, const char *message, int force);
```

Returns native integer status.

Tag-name strings omit the `refs/tags/` prefix.

## `git_tag_create_lightweight`

```c
int git_tag_create_lightweight( git_oid *oid, git_repository *repo, const char *tag_name, const git_object *target, int force);
```

Returns native integer status.

Tag-name strings omit the `refs/tags/` prefix.

## `git_tag_delete`

```c
int git_tag_delete( git_repository *repo, const char *tag_name);
```

Returns native integer status.

Tag-name strings omit the `refs/tags/` prefix.

## `git_tag_free`

```c
void git_tag_free(git_tag *tag);
```

## `git_tag_list`

```c
int git_tag_list( git_strarray *tag_names, git_repository *repo);
```

Returns native integer status.

Tag-name strings omit the `refs/tags/` prefix.

## `git_tag_list_match`

```c
int git_tag_list_match( git_strarray *tag_names, const char *pattern, git_repository *repo);
```

Returns native integer status.

Tag-name strings omit the `refs/tags/` prefix.

## `git_tag_lookup`

```c
int git_tag_lookup( git_tag **out, git_repository *repo, const git_oid *id);
```

Returns native integer status.

Typed result output: `out`.

## `git_tag_message`

```c
const char * git_tag_message(const git_tag *tag);
```

Returns `const char *`.

## `git_tag_name`

```c
const char * git_tag_name(const git_tag *tag);
```

Returns `const char *`.

## `git_tag_peel`

```c
int git_tag_peel( git_object **tag_target_out, const git_tag *tag);
```

Returns native integer status.

## `git_tag_tagger`

```c
const git_signature * git_tag_tagger(const git_tag *tag);
```

Returns `const git_signature *`.

## `git_tag_target_id`

```c
const git_oid * git_tag_target_id(const git_tag *tag);
```

Returns `const git_oid *`.

## `git_tag_target_type`

```c
git_object_t git_tag_target_type(const git_tag *tag);
```

Returns a `git_object_t` value.

## `git_transaction_commit`

```c
int git_transaction_commit(git_transaction *tx);
```

Returns native integer status.

## `git_transaction_free`

```c
void git_transaction_free(git_transaction *tx);
```

## `git_transaction_lock_ref`

```c
int git_transaction_lock_ref(git_transaction *tx, const char *refname);
```

Returns native integer status.

## `git_transaction_new`

```c
int git_transaction_new( git_transaction **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_transaction_remove`

```c
int git_transaction_remove(git_transaction *tx, const char *refname);
```

Returns native integer status.

## `git_transaction_set_symbolic_target`

```c
int git_transaction_set_symbolic_target(git_transaction *tx, const char *refname, const char *target, const git_signature *sig, const char *msg);
```

Returns native integer status.

## `git_transaction_set_target`

```c
int git_transaction_set_target(git_transaction *tx, const char *refname, const git_oid *target, const git_signature *sig, const char *msg);
```

Returns native integer status.

## `git_tree_entry_byindex`

```c
const git_tree_entry * git_tree_entry_byindex( const git_tree *tree, size_t idx);
```

Returns `const git_tree_entry *`.

The index argument is zero-based.

## `git_tree_entry_byname`

```c
const git_tree_entry * git_tree_entry_byname( const git_tree *tree, const char *filename);
```

Returns `const git_tree_entry *`.

## `git_tree_entry_bypath`

```c
int git_tree_entry_bypath( git_tree_entry **out, const git_tree *root, const char *path);
```

Returns native integer status.

Typed result output: `out`.

The output is an owned `git_tree_entry *`; release it with `git_tree_entry_free`.

## `git_tree_entry_filemode`

```c
git_filemode_t git_tree_entry_filemode(const git_tree_entry *entry);
```

Returns a `git_filemode_t` value.

## `git_tree_entry_free`

```c
void git_tree_entry_free(git_tree_entry *entry);
```

## `git_tree_entry_id`

```c
const git_oid * git_tree_entry_id(const git_tree_entry *entry);
```

Returns `const git_oid *`.

## `git_tree_entry_name`

```c
const char * git_tree_entry_name(const git_tree_entry *entry);
```

Returns `const char *`.

## `git_tree_entry_type`

```c
git_object_t git_tree_entry_type(const git_tree_entry *entry);
```

Returns a `git_object_t` value.

## `git_tree_entrycount`

```c
size_t git_tree_entrycount(const git_tree *tree);
```

Returns the count as `size_t`.

## `git_tree_free`

```c
void git_tree_free(git_tree *tree);
```

## `git_tree_lookup`

```c
int git_tree_lookup( git_tree **out, git_repository *repo, const git_oid *id);
```

Returns native integer status.

Typed result output: `out`.

## `git_tree_walk`

```c
int git_tree_walk( const git_tree *tree, git_treewalk_mode mode, git_treewalk_cb callback, void *payload);
```

Returns native integer status.

The callback receives the relative directory prefix, a tree entry and caller payload. Callback result 0 continues, a positive result omits that subtree in pre-order traversal, and a negative result is the cancellation status returned to the caller.

```c
typedef int (*git_treewalk_cb)( const char *root, const git_tree_entry *entry, void *payload);
```

## `git_treebuilder_free`

```c
void git_treebuilder_free(git_treebuilder *bld);
```

## `git_treebuilder_insert`

```c
int git_treebuilder_insert( const git_tree_entry **out, git_treebuilder *bld, const char *filename, const git_oid *id, git_filemode_t filemode);
```

Returns native integer status.

Typed result output: `out`.

The optional entry output accepts NULL. A tree-entry validation refusal uses `GIT_ERROR` with `GIT_ERROR_TREE`.

## `git_treebuilder_new`

```c
int git_treebuilder_new( git_treebuilder **out, git_repository *repo, const git_tree *source);
```

Returns native integer status.

Typed result output: `out`.

## `git_treebuilder_remove`

```c
int git_treebuilder_remove( git_treebuilder *bld, const char *filename);
```

Returns native integer status.

## `git_treebuilder_write`

```c
int git_treebuilder_write( git_oid *id, git_treebuilder *bld);
```

Returns native integer status.

## `git_worktree_add`

```c
int git_worktree_add( git_worktree **out, git_repository *repo, const char *name, const char *path, const git_worktree_add_options *opts);
```

Returns native integer status.

Typed result output: `out`.

The options pointer accepts NULL to select default options.

## `git_worktree_free`

```c
void git_worktree_free(git_worktree *wt);
```

## `git_worktree_is_locked`

```c
int git_worktree_is_locked(git_buf *reason, const git_worktree *wt);
```

Returns 0 for unlocked, a positive integer for locked, or a negative failure status. The optional reason output is a byte-counted git_buf.

The reason output is a byte-counted `git_buf`.

An omitted lock reason is returned as an empty buffer.

## `git_worktree_is_prunable`

```c
int git_worktree_is_prunable(git_worktree *wt, git_worktree_prune_options *opts);
```

Returns 1 for eligible, 0 for ineligible, or a negative failure status.

## `git_worktree_list`

```c
int git_worktree_list(git_strarray *out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

The output string array contains linked working-tree names.

## `git_worktree_lock`

```c
int git_worktree_lock(git_worktree *wt, const char *reason);
```

Returns native integer status.

A NULL reason pointer omits the lock reason.

## `git_worktree_lookup`

```c
int git_worktree_lookup( git_worktree **out, git_repository *repo, const char *name);
```

Returns native integer status.

Typed result output: `out`.

## `git_worktree_name`

```c
const char * git_worktree_name(const git_worktree *wt);
```

Returns `const char *`.

Returns the worktree name.

## `git_worktree_open_from_repository`

```c
int git_worktree_open_from_repository( git_worktree **out, git_repository *repo);
```

Returns native integer status.

Typed result output: `out`.

## `git_worktree_path`

```c
const char * git_worktree_path(const git_worktree *wt);
```

Returns `const char *`.

Returns the working-directory pathname.

## `git_worktree_prune`

```c
int git_worktree_prune(git_worktree *wt, git_worktree_prune_options *opts);
```

Returns native integer status.

## `git_worktree_unlock`

```c
int git_worktree_unlock(git_worktree *wt);
```

Returns native integer status.

## `git_worktree_validate`

```c
int git_worktree_validate(const git_worktree *wt);
```

Returns native integer status.

## `libnex2.pc`

The installed file `lib/pkgconfig/libnex2.pc` is pkg-config metadata for package `libnex2`. With its directory on the pkg-config search path, `pkg-config --cflags --libs libnex2` emits shell-tokenized compiler and linker arguments for the installed library on stdout.

## `config`

A caller-selected configuration pathname, or `config` inside a repository metadata directory, contains Git configuration text. The text has section headers `[<section>]` or `[<section> "<subsection>"]` and assignment lines `<variable> = <value>`; a variable can also be written without an assignment. API keys use `<section>.<variable>` or `<section>.<subsection>.<variable>`. Included files are named by `path` assignments in `[include]` or `[includeIf "<condition>"]` sections. Condition syntax includes `gitdir:<pattern>`, `gitdir/i:<pattern>` and `onbranch:<pattern>`.

The exchanged settings are:

| Key | Input meaning |
| --- | --- |
| `init.defaultBranch` | Initial branch name. |
| `core.repositoryformatversion` | Repository format identifier. |
| `extensions.worktreeConfig` | Worktree configuration switch. |
| `core.abbrev` | Object-identity abbreviation length. |
| `core.excludesFile` | User ignore-file pathname. |
| `core.attributesFile` | User attribute-file pathname. |
| `core.safecrlf` | Line-ending safety policy. |
| `core.logallrefupdates` | Reflog recording policy. |
| `user.name`, `user.email` | Configured identity components. |
| `merge.ff` | Merge preference. |
| `mailmap.blob` | Mailmap object expression. |
| `mailmap.file` | Mailmap file pathname. |

Remote sections use `[remote "<name>"]` with `url`, `pushurl`, `fetch` and `push` entries; branch sections use `[branch "<name>"]` with `remote` and `merge` entries; submodule sections use `[submodule "<name>"]` with `url` and `branch` entries. Reference mappings are refspec strings.

## `.gitconfig`

The global configuration filename is `.gitconfig` beneath the user's `HOME` directory, or a directory selected through `GIT_OPT_SET_SEARCH_PATH` for the global level. Its contents are Git configuration text.

## `config.worktree`

The worktree configuration filename is `config.worktree` in its repository metadata directory. Its contents are Git configuration text.

## `.git`

An ordinary working directory uses `.git` for its repository metadata. A separate or linked repository uses a `.git` text file with a line of the form `gitdir: <metadata-path>`. A bare repository's metadata directory is the repository location itself.

Template files use paths relative to the selected template directory and appear under the repository metadata directory with those same relative paths. Working-directory file outputs occupy repository-relative paths and carry file bytes, executable status, or symbolic-link target text.

## `.gitignore`

`.gitignore` files occur in working-directory directories. Repository exclusions use `info/exclude` beneath the metadata directory; the configured user exclusion file is another caller-selected pathname. These are line-delimited Git ignore-pattern text files. The temporary-rule string accepted by `git_ignore_add_rule` uses the same line-delimited form.

## `.gitattributes`

Directory attribute files are named `.gitattributes`. Repository overrides use `info/attributes` beneath the metadata directory; a selected system search directory contains `gitattributes`. A configured user attribute source is a caller-selected pathname.

Each text line consists of a path pattern followed by whitespace-separated attribute assignments: `<attribute>`, `-<attribute>`, `!<attribute>` or `<attribute>=<value>`. Attribute names exchanged for content conversion include `text`, `eol`, `ident` and `diff`; custom filter selection can use caller-chosen attribute names.

## `.mailmap`

The working-directory mailmap filename is `.mailmap`. The same text format is accepted through `git_mailmap_from_buffer` or through configured file and blob sources.

Non-comment mapping lines have one of these forms:

```text
<canonical-name> <canonical-email-in-angle-brackets> <original-name> <original-email-in-angle-brackets>
<canonical-name> <canonical-email-in-angle-brackets> <original-email-in-angle-brackets>
<canonical-name> <original-email-in-angle-brackets>
<canonical-email-in-angle-brackets> <original-email-in-angle-brackets>
```

The placeholders whose names end in `-in-angle-brackets` include the literal `<` and `>` around the email address.

## `.gitmodules`

The declaration file is `.gitmodules` at the containing working-directory root. It uses Git configuration text with `[submodule "<name>"]` sections and `path`, `url` and `branch` entries. The `path` entry is repository-relative; `url` carries the source location; `branch` carries the selected branch name. Repository-local submodule configuration uses `[submodule "<name>"]` sections in the repository configuration.

## `shallow`

The repository metadata file `shallow`, when present, contains full hexadecimal boundary object identities, one identity per newline-terminated text line.

## `objects`

An object database directory is named `objects` within repository metadata. Loose-object paths have the form `objects/<first-two-hex-digits>/<remaining-hex-digits>`. Loose-object files use the Git loose-object format. Pack and index files use the Git packfile and pack-index formats in the `objects/pack` directory. The object database and pack-ingestion APIs also accept caller-selected directory paths.

## `pack`

Pack exchange uses Git packfile bytes. Its leading magic is `PACK`, followed by the binary pack header, packed objects and trailer in the Git packfile format. `git_packbuilder_write_buf` returns these bytes in a `git_buf`; `git_indexer_append` accepts pack bytes with an explicit length.

The pack header has four `PACK` bytes, a four-byte unsigned big-endian version field, and a four-byte unsigned big-endian object count.

## `bundle`

A bundle is supplied at a caller-selected local file pathname through the remote URL argument. Its header is line-oriented text followed by a blank line and Git packfile bytes. The opening line is `# v<version> git bundle`. Capability lines use `@<capability>`; the object-format capability is `@object-format=<format>`. Prerequisite lines use `-<full-object-identity> <description>`. Reference lines use `<full-object-identity> <reference-name>`. Header identities are hexadecimal. Each header line ends with a newline.

## `git-upload-pack`

For a smart HTTP source, a repository URL addresses Git's upload-pack service. Advertisement uses `GET <repository-url>/info/refs?service=git-upload-pack` and fetch uses `POST <repository-url>/git-upload-pack` with Git protocol request bytes.

The fetch request media type is `application/x-git-upload-pack-request`. Response media types are `application/x-git-upload-pack-advertisement` and `application/x-git-upload-pack-result`, carried by `Content-Type`. HTTP body framing is indicated by decimal `Content-Length` or `Transfer-Encoding: chunked`. Bodies carry the standard Git advertisement, negotiation and pack-transfer forms.
