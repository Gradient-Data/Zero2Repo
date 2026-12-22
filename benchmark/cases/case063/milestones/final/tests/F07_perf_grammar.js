// feature: F07
export default grammar({
  name: 'edit_performance',
  extras: $ => [/\s/],
  rules: {
    document: $ => repeat(choice($.identifier_statement, $.block_statement)),
    identifier_statement: $ => seq($.identifier, ';'),
    block_statement: $ => seq('[', $.block_text, ']', ';'),
    identifier: $ => choice($.a_identifier, $.other_identifier),
    a_identifier: _ => /a[a-z]*/,
    other_identifier: _ => /[b-z][a-z]*/,
    block_text: _ => /[a-z]+/,
  },
});
