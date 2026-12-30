// Keep the existing synchronous navigation guards; resume only after an explicit choice.
export function setupDiscardConfirmation(doc = document) {
  const dialog = doc.getElementById('discard-dialog');
  const message = doc.getElementById('discard-message');
  let pending = null;
  doc.getElementById('discard-keep').onclick = () => {
    pending = null;
    dialog.close();
  };
  doc.getElementById('discard-accept').onclick = () => {
    const action = pending;
    pending = null;
    dialog.close();
    action?.();
  };
  dialog.addEventListener('cancel', () => { pending = null; });
  dialog.addEventListener('close', () => { if (!dialog.open) pending = null; });
  return (subject, onDiscard) => {
    if (dialog.open) return;
    const leaving = subject === '帳目';
    doc.getElementById('discard-title').textContent = leaving ? '離開記一筆？' : '放棄修改？';
    doc.getElementById('discard-keep').textContent = leaving ? '繼續填寫' : '繼續編輯';
    doc.getElementById('discard-accept').textContent = leaving ? '確認離開' : '放棄修改';
    message.textContent = leaving ? '離開後會清除這次在各日期、門市填寫的未儲存帳目。' : `尚未儲存的${subject}修改將不會保留。`;
    pending = onDiscard;
    dialog.showModal();
  };
}
