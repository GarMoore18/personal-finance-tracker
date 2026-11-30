import { useId } from 'react';
import { Icon } from './Icon';

export function FilePicker({ label, description, accept, disabled, onChoose }: {
  label: string; description: string; accept: string; disabled?: boolean; onChoose: (file: File) => void;
}) {
  const id = useId();
  return (
    <label className="file-picker">
      <input className="file-picker-input" type="file" accept={accept} disabled={disabled}
        aria-labelledby={id} aria-describedby={id + '-help'} onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = '';
          if (file) onChoose(file);
        }} />
      <span className="file-picker-icon"><Icon name="upload" /></span>
      <span className="file-picker-copy">
        <strong id={id}>{label}</strong>
        <small id={id + '-help'}>{description}</small>
      </span>
      <span className="file-picker-browse" aria-hidden="true">Browse</span>
    </label>
  );
}
