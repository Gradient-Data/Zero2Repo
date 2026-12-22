// feature: F04
export default grammar({
  name: 'source_probe',
  rules: {
    document: $ => repeat($.statement),
    statement: $ => seq($.name, '=', $.value, ';'),
    name: _ => /[a-z]+/,
    value: _ => /[^;@\s]+/,
  },
});
