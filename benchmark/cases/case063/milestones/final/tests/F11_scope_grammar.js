// feature: F11
export default grammar({
  name: 'scope_probe',
  extras: $ => [/\s/],
  rules: {
    document: $ => repeat($._item),
    _item: $ => choice($.definition, $.reference, $.block, $.sealed_block),
    definition: $ => seq('let', field('name', $.name), '=', field('value', $.name), ';'),
    reference: $ => seq('use', field('name', $.name), ';'),
    block: $ => seq('{', repeat($._item), '}'),
    sealed_block: $ => seq('sealed', '{', repeat($._item), '}'),
    name: _ => /[a-z]+/,
  },
});
