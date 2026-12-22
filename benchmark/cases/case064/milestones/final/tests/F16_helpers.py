# feature: F16
"""Elapsed capture scheduling and callback-time history observations."""
UNDO_JS = r'''
async function undoPause(ms) {
  await new Promise(resolve => setTimeout(resolve, ms));
}
function recordUndoEvents(manager) {
  const rows=[];
  for (const kind of ['stack-item-added','stack-item-updated','stack-item-popped']) {
    manager.on(kind, event => {
      if(kind==='stack-item-added') event.stackItem.meta.set('cursor', `cursor-${rows.length}`);
      rows.push({kind,type:event.type,cursor:event.stackItem.meta.get('cursor')});
    });
  }
  manager.on('stack-cleared', event => rows.push({kind:'stack-cleared',
    undo:event.undoStackCleared,redo:event.redoStackCleared}));
  return rows;
}
'''
