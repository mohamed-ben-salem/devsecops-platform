import { Card, Empty, Progress, Space, Typography } from 'antd';
import { ArrowUpOutlined } from '@ant-design/icons';
import { AnimatePresence, motion } from 'motion/react';
import { currency, formatDate, statusLabel, statusMeta } from '../format.js';
import { easeOut } from '../motion.js';

const { Text } = Typography;

export default function StatusPanel({ orders, onView }) {
  const total = orders.length;
  const paid = orders.filter((order) => order.status === 'paid').length;
  const pending = orders.filter((order) => order.status === 'pending').length;
  const refunded = orders.filter((order) => order.status === 'refunded').length;
  const paidPercent = total ? Math.round((paid / total) * 100) : 0;
  const recent = orders.slice(0, 4);

  const rows = [
    { key: 'paid', count: paid },
    { key: 'pending', count: pending },
    { key: 'refunded', count: refunded }
  ];

  return (
    <div className="side-stack">
      <motion.div
        initial={{ opacity: 0, x: 22 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.5, delay: 0.36, ease: easeOut }}
      >
        <Card className="soft-card panel-card health-card" styles={{ body: { padding: 22 } }}>
          <div className="panel-head compact">
            <Space direction="vertical" size={2}>
              <Text strong className="panel-title">Payment health</Text>
              <Text className="panel-subtitle">Share of orders settled successfully.</Text>
            </Space>
            <span className="trend-pill"><ArrowUpOutlined /> live</span>
          </div>
          <motion.div
            className="health-body"
            initial={{ opacity: 0, scale: 0.86 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.55, delay: 0.48, ease: easeOut }}
          >
            <Progress
              type="dashboard"
              percent={paidPercent}
              size={164}
              strokeColor="#2f7d5c"
              trailColor="#efede7"
              strokeWidth={9}
              format={(percent) => (
                <span className="progress-label">
                  {percent}%
                  <small>paid</small>
                </span>
              )}
            />
          </motion.div>
          <div className="legend-list">
            {rows.map((row) => {
              const meta = statusMeta[row.key];
              return (
                <div className="legend-row" key={row.key}>
                  <span className="legend-meta">
                    <span className="legend-dot" style={{ backgroundColor: meta.color }} />
                    {meta.label}
                  </span>
                  <Text strong>{row.count}</Text>
                </div>
              );
            })}
          </div>
        </Card>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, x: 22 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.5, delay: 0.44, ease: easeOut }}
      >
        <Card className="soft-card panel-card" styles={{ body: { padding: 22 } }}>
          <div className="panel-head compact">
            <Space direction="vertical" size={2}>
              <Text strong className="panel-title">Recent activity</Text>
              <Text className="panel-subtitle">Latest orders across the storefront.</Text>
            </Space>
          </div>
          {recent.length === 0 ? (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="No recent activity" />
          ) : (
            <div className="activity-list">
              <AnimatePresence initial={false} mode="popLayout">
                {recent.map((order) => (
                  <motion.button
                    layout
                    type="button"
                    className="activity-button"
                    key={order.id}
                    initial={{ opacity: 0, y: 10, scale: 0.98 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, x: -14, scale: 0.98 }}
                    transition={{ duration: 0.28, ease: easeOut }}
                    whileHover={{ x: 3 }}
                    whileTap={{ scale: 0.99 }}
                    onClick={() => onView(order)}
                  >
                    <span className="activity-title">Order #{order.id} · {currency(order.amount)}</span>
                    <span className="activity-meta">
                      {order.customer} · {statusLabel(order.status)} · {formatDate(order.createdAt)}
                    </span>
                  </motion.button>
                ))}
              </AnimatePresence>
            </div>
          )}
        </Card>
      </motion.div>
    </div>
  );
}
