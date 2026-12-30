import { Card, Col, Row, Statistic, Tag } from 'antd';
import {
  ArrowUpOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  CreditCardOutlined,
  ShoppingCartOutlined
} from '@ant-design/icons';
import { motion } from 'motion/react';
import { currency } from '../format.js';
import { easeOut } from '../motion.js';

export default function OverviewCards({ orders }) {
  const total = orders.length;
  const gross = orders.reduce((sum, order) => sum + Number(order.amount || 0), 0);
  const paid = orders.filter((order) => order.status === 'paid');
  const attention = orders.filter((order) => order.status === 'pending' || order.status === 'refunded');
  const paidValue = paid.reduce((sum, order) => sum + Number(order.amount || 0), 0);

  const cards = [
    {
      title: 'Total orders',
      value: total,
      icon: <ShoppingCartOutlined />,
      tone: 'sage',
      hint: 'All time',
      tag: <Tag className="live-tag" bordered={false} icon={<ArrowUpOutlined />}>Live</Tag>
    },
    {
      title: 'Gross volume',
      value: gross,
      icon: <CreditCardOutlined />,
      tone: 'sand',
      hint: `${currency(paidValue)} settled`,
      formatter: currency,
      tag: <Tag className="live-tag" bordered={false} icon={<ArrowUpOutlined />}>Live</Tag>
    },
    {
      title: 'Paid orders',
      value: paid.length,
      icon: <CheckCircleOutlined />,
      tone: 'mint',
      hint: total ? `${Math.round((paid.length / total) * 100)}% of orders` : 'No orders yet',
      tag: <Tag className="live-tag" bordered={false} icon={<ArrowUpOutlined />}>Live</Tag>
    },
    {
      title: 'Needs attention',
      value: attention.length,
      icon: <ClockCircleOutlined />,
      tone: 'clay',
      hint: 'Pending or refunded',
      tag: attention.length > 0
        ? <Tag color="warning" bordered={false}>Review</Tag>
        : <Tag className="live-tag" bordered={false}>Clear</Tag>
    }
  ];

  return (
    <Row gutter={[16, 16]} className="overview-row">
      {cards.map((card, index) => (
        <Col xs={24} sm={12} xl={6} key={card.title}>
          <motion.div
            className="metric-motion"
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.12 + index * 0.07, ease: easeOut }}
            whileHover={{ y: -5 }}
          >
            <Card className="soft-card metric-card">
              <div className="metric-top">
                <span className="metric-label">{card.title}</span>
                <span className={`metric-icon tone-${card.tone}`}>{card.icon}</span>
              </div>
              <Statistic
                value={card.value}
                formatter={card.formatter}
                valueStyle={{ fontSize: 26, fontWeight: 700, color: '#1f2933', lineHeight: 1.25 }}
              />
              <div className="metric-foot">
                {card.tag}
                <span>{card.hint}</span>
              </div>
            </Card>
          </motion.div>
        </Col>
      ))}
    </Row>
  );
}
