// feature: F01
#include "quorvex/parser.h"

enum TokenType {
  ZERO_WIDTH_TOKEN
};

void *quorvex_epsilon_external_tokens_external_scanner_create() {
  return NULL;
}

bool quorvex_epsilon_external_tokens_external_scanner_scan(
  void *payload,
  TSLexer *lexer,
  const bool *valid_symbols
) {
  lexer->result_symbol = ZERO_WIDTH_TOKEN;
  return valid_symbols[ZERO_WIDTH_TOKEN] && lexer->lookahead == 'h';
}

unsigned quorvex_epsilon_external_tokens_external_scanner_serialize(
  void *payload,
  char *buffer
) {
  return 0;
}

void quorvex_epsilon_external_tokens_external_scanner_deserialize(
  void *payload,
  const char *buffer,
  unsigned length
) {}

void quorvex_epsilon_external_tokens_external_scanner_destroy(void *payload) {}

