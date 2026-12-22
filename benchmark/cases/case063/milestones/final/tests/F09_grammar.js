// feature: F09
export default grammar({
  name: 'traversal',
  extras: $ => [/\s/, $.comment],
  supertypes: $ => [$._value],
  rules: {
    document: $ => repeat($.statement),
    statement: $ => seq('let', field('item', alias($.identifier, $.binding)), '=', field('value', $._value), ';'),
    _value: $ => choice($.number, $.group, $.identifier),
    group: $ => seq('(', field('inner', $.number), ')'),
    identifier: _ => /[a-z]+/,
    number: _ => /[0-9]+/,
    comment: _ => /#[^\n]*/,
  },
});
