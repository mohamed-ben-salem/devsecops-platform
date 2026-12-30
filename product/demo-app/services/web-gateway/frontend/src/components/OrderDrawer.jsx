import { Button, Descriptions, Divider, Drawer, Space, Timeline, Typography } from 'antd';
import { CreditCardOutlined, FileTextOutlined } from '@ant-design/icons';
import { currency, formatDate, initials } from '../format.js';
import StatusTag from './StatusTag.jsx';

const { Text } = Typography;

export default function OrderDrawer({ order, onClose }) {
  return (
    <Drawer
      title={order ? `Order #${order.id}` : 'Order'}
      open={Boolean(order)}
      onClose={onClose}
      width={440}
      extra={order ? <StatusTag status={order.status} /> : null}
    >
      {order && (
        <>
          <div className="drawer-hero">
            <div className="drawer-avatar">{initials(order.customer)}</div>
            <div>
              <Text strong className="drawer-customer">{order.customer}</Text>
              <Text type="secondary">{order.item}</Text>
            </div>
          </div>
          <Descriptions
            column={1}
            size="small"
            colon={false}
            labelStyle={{ color: '#8a8f98', width: 136 }}
          >
            <Descriptions.Item label="Amount"><Text strong>{currency(order.amount)}</Text></Descriptions.Item>
            <Descriptions.Item label="Status"><StatusTag status={order.status} /></Descriptions.Item>
            <Descriptions.Item label="Created">{formatDate(order.createdAt)}</Descriptions.Item>
            <Descriptions.Item label="Payment">
              <Space size={6}>
                <CreditCardOutlined />
                <span>{order.status === 'paid' ? 'Captured by Souk Pay sandbox' : 'Awaiting capture'}</span>
              </Space>
            </Descriptions.Item>
          </Descriptions>
          <Divider />
          <Text strong className="drawer-section-title">Order timeline</Text>
          <Timeline
            className="order-timeline"
            items={[
              {
                color: '#2f7d5c',
                children: (
                  <>
                    <Text strong>Order created</Text>
                    <div className="timeline-meta">{formatDate(order.createdAt)}</div>
                  </>
                )
              },
              {
                color: order.status === 'paid' ? '#2f7d5c' : '#c27a1a',
                children: (
                  <>
                    <Text strong>
                      {order.status === 'paid'
                        ? 'Payment captured'
                        : order.status === 'refunded'
                          ? 'Refund issued'
                          : 'Payment pending'}
                    </Text>
                    <div className="timeline-meta">
                      {order.status === 'paid'
                        ? 'Souk Pay sandbox approved the charge.'
                        : order.status === 'refunded'
                          ? 'The payment was returned to the customer.'
                          : 'The order is waiting for payment confirmation.'}
                    </div>
                  </>
                )
              }
            ]}
          />
          <Button block icon={<FileTextOutlined />} onClick={() => window.print()}>
            Print order summary
          </Button>
        </>
      )}
    </Drawer>
  );
}
