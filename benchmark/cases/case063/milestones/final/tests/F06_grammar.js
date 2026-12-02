// feature: F06
export default grammar({
  name: 'traversal',
  extras: $ => [/\s/, $.comment],
  rules: {
    document: $ => repeat($.statement),
    statement: $ => seq('let', field('item', alias($.identifier, $.binding)), $._tail),
    _tail: $ => seq('=', field('value', choice($.number, $.group, $.identifier)), ';'),
    group: $ => seq('(', field('inner', $.number), ')'),
    identifier: _ => /[a-z]+/,
    number: _ => /[0-9]+/,
    comment: _ => /#[^\n]*/,
  },
});
