// feature: F02
export default grammar({
  name: 'inspection',
  supertypes: $ => [$._expression],
  rules: {
    document: $ => seq('let', field('item', alias($.identifier, $.binding)), $._tail),
    _tail: $ => seq('=', field('value', $._expression), ';'),
    _expression: $ => choice($.identifier, $.number),
    identifier: _ => /[a-z]+/,
    number: _ => /[0-9]+/,
  },
});
