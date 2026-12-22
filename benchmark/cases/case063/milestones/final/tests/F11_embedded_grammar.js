// feature: F11
export default grammar({
  name: 'embedded_probe',
  extras: $ => [/\s/],
  rules: {
    document: $ => repeat(choice($.pair, $.number)),
    pair: _ => /[a-z]+[0-9]+/,
    number: _ => /[0-9]+/,
  },
});
