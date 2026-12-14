// jsdom has no <dialog> modal API; the app's dialogs open in `ngAfterViewInit`
// and report closing through the native 'close' event, so mirror just that.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.open = false;
  this.dispatchEvent(new Event('close'));
};
