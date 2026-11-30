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

export function DateControl({ type, ...props }: DateProps) {
  return (
    <span className={type === 'month' ? 'field-control field-date date-field date-field-month' : 'field-control field-date date-field'}>
      <input {...props} type={type} />
      <Icon name="calendar" />
    </span>
  );
}
