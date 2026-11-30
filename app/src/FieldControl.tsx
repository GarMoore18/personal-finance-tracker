import type { ComponentProps } from 'react';
import { Icon } from './Icon';

export function SelectControl(props: ComponentProps<'select'>) {
  return (
    <span className="field-control">
      <select {...props} />
      <Icon name="chevron" />
    </span>
  );
}

type DateProps = Omit<ComponentProps<'input'>, 'type'> & { type: 'date' | 'month' };

export function DateControl(props: DateProps) {
  return (
    <span className="field-control field-date">
      <input {...props} />
      <Icon name="calendar" />
    </span>
  );
}
