# feature: F11
"""Direct public position projections; null is preserved, failures propagate."""
POSITION_JS = r'''
import * as dpos from 'lib0/delta/position';
function absoluteAt(anchor, doc, node, follow = undefined) {
  const p = Y.createAbsolutePositionFromRelativePosition(anchor, doc, follow);
  return p === null ? null : {sameNode:p.type === node,index:p.index,assoc:p.assoc};
}
function deepAt(p) {
  return p === null ? null : {path:p.path,assoc:p.assoc};
}
'''
