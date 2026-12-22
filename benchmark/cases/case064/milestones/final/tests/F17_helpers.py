# feature: F17
"""Subdocument events captured as public instance sets, with no ordering oracle."""

SUBDOC_JS = r'''
function f17RecordEvents(parent) {
  const events = [];
  parent.on('subdocs', ({added, removed, loaded}) => events.push({
    added: Array.from(added), removed: Array.from(removed), loaded: Array.from(loaded)
  }));
  return events;
}
function f17ProjectEvents(events, refs) {
  return events.map(event => Object.fromEntries(
    ['added', 'removed', 'loaded'].map(key =>
      [key, event[key].map(doc => refs.indexOf(doc)).sort((a, b) => a - b)])));
}
function f17EventUnion(events, refs) {
  const combined = Object.fromEntries(['added', 'removed', 'loaded'].map(key =>
    [key, Array.from(new Set(events.flatMap(event => event[key])))]));
  return f17ProjectEvents([combined], refs)[0];
}
function f17Membership(parent, refs) {
  const current = parent.getSubdocs();
  return {size: current.size, members: refs.map(doc => current.has(doc))};
}
'''
