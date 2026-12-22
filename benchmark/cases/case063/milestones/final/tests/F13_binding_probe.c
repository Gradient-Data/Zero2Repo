// feature: F13
#include <quorvex/api.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int suite_validate_language(const TSLanguage *language) {
  const char *sources[] = {"alpha:17;", "beta:3; gamma:42;"};
  const char *tokens[][4] = {{"alpha", "17", NULL, NULL}, {"beta", "3", "gamma", "42"}};
  TSParser *parser = ts_parser_new();
  if (!language || !parser || !ts_parser_set_language(parser, language)) {
    fprintf(stderr, "The binding did not export a usable language\n");
    if (parser) ts_parser_delete(parser);
    return 1;
  }
  int result = 0;
  for (unsigned scenario = 0; scenario < 2; ++scenario) {
    const char *source = sources[scenario];
    TSTree *tree = ts_parser_parse_string(parser, NULL, source, strlen(source));
    if (!tree) { result = 2; break; }
    TSNode root = ts_tree_root_node(tree);
    if (ts_node_has_error(root) || strcmp(ts_node_type(root), "document") ||
        ts_node_named_child_count(root) != scenario + 1 ||
        ts_node_start_byte(root) != 0 || ts_node_end_byte(root) != strlen(source)) result = 3;
    for (unsigned pair = 0; pair < scenario + 1; ++pair) {
      TSNode node = ts_node_named_child(root, pair);
      if (strcmp(ts_node_type(node), "pair") || ts_node_named_child_count(node) != 2) result = 3;
      for (unsigned field = 0; field < 2; ++field) {
        TSNode child = ts_node_named_child(node, field);
        const char *kind = field == 0 ? "key" : "number";
        if (strcmp(ts_node_type(child), kind) || ts_node_named_child_count(child) != 0) result = 3;
        unsigned start = ts_node_start_byte(child), end = ts_node_end_byte(child);
        const char *expected = tokens[scenario][pair * 2 + field];
        if (start > end || end > strlen(source) || end - start != strlen(expected) ||
            memcmp(source + start, expected, strlen(expected))) result = 4;
      }
    }
    ts_tree_delete(tree);
    if (result) break;
  }
  ts_parser_delete(parser);
  if (result) fprintf(stderr, "The exported language did not parse the caller grammar correctly: %d\n", result);
  return result;
}
