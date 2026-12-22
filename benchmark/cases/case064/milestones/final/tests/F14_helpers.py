# feature: F14
"""Attributed-view scenarios and independent correction/stream assertions."""
from F13_helpers import attributed_state, apply_attributed_edit
from F05_helpers import assert_semantic_equal

VIEW_JS = r'''
import * as delta from 'lib0/delta';
function reviewPair(build) {
  const base=new Y.Doc({gc:false});
  const doc=new Y.Doc({gc:false,isSuggestionDoc:true});
  const renderer=Y.createDiffRenderer(base,doc,{attributions:Y.createContentMap()});
  build(base.get('r'));
  const root=doc.get('r'); root.useRenderer(renderer);
  return {base,doc,root,renderer};
}
function recordView(root) {
  const initial=root.delta.toJSON(), events=[], checkpoints=[];
  root.on('delta',d=>events.push(d.toJSON()));
  return {initial,events,checkpoints, checkpoint() {
    checkpoints.push({end:events.length,cache:root.delta.toJSON(),fresh:root.toDeltaDeep().toJSON()});
  }};
}
'''


def apply_view_change(state, change):
    """Replay the public edit notation through the same checked interpreter."""
    return apply_attributed_edit(state, change)


def assert_correction(observation, expected_before, expected_after=None, *, expected_corrected=None):
    before = attributed_state(observation['before'])
    assert_semantic_equal(before, expected_before)
    assert observation['fix'] is not None, 'Refused displayed edit needs a correction'
    corrected = apply_attributed_edit(apply_attributed_edit(before, observation['edit']), observation['fix'])
    expected_after = expected_before if expected_after is None else expected_after
    assert_semantic_equal(corrected, expected_after if expected_corrected is None else expected_corrected)
    assert_semantic_equal(attributed_state(observation['after']), expected_after)


def assert_view_stream(record, initial, expected_states):
    assert_semantic_equal(attributed_state(record['initial']), initial)
    assert len(record['checkpoints']) == len(expected_states)
    state, start = initial, 0
    for checkpoint, expected in zip(record['checkpoints'], expected_states):
        for event in record['events'][start:checkpoint['end']]:
            state = apply_view_change(state, event)
        start = checkpoint['end']
        assert_semantic_equal(state, expected)
        assert_semantic_equal(attributed_state(checkpoint['cache']), expected)
        assert_semantic_equal(attributed_state(checkpoint['fresh']), expected)
    assert start == len(record['events'])
