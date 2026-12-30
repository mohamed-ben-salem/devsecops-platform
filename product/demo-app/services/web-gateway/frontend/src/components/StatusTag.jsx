import { Tag } from 'antd';
import { statusMeta } from '../format.js';

export default function StatusTag({ status }) {
  const meta = statusMeta[status] || statusMeta.cancelled;
  return (
    <Tag
      className="status-tag"
      bordered={false}
      style={{ color: meta.color, backgroundColor: meta.bg }}
    >
      {meta.label}
    </Tag>
  );
}
