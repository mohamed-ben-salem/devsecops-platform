import { useState } from 'react';
import { Avatar, Button, Card, Empty, Input, Segmented, Space, Table, Typography } from 'antd';
import { RightOutlined, SearchOutlined } from '@ant-design/icons';
import { motion } from 'motion/react';
import { currency, formatShortDate, initials } from '../format.js';
import { easeOut } from '../motion.js';
import StatusTag from './StatusTag.jsx';

const { Text } = Typography;

const filterOptions = [
  { label: 'All', value: 'all' },
  { label: 'Paid', value: 'paid' },
  { label: 'Pending', value: 'pending' },
  { label: 'Refunded', value: 'refunded' }
];

export default function OrderTable({
  orders,
  loading,
  query,
  statusFilter,
  onStatusChange,
  onSearch,
  onView
}) {
  const [searchText, setSearchText] = useState(query);

  const columns = [
    {
      title: 'Order',
      key: 'order',
      width: 145,
      render: (_, order) => (
        <div className="order-cell">
          <span className="order-id">#{order.id}</span>
          <span className="order-item">{order.item}</span>
        </div>
      )
    },
    {
      title: 'Customer',
      key: 'customer',
      width: 155,
      render: (_, order) => (
        <div className="customer-cell">
          <Avatar size={32} className="customer-avatar">{initials(order.customer)}</Avatar>
          <Text strong className="customer-name">{order.customer}</Text>
        </div>
      )
    },
    {
      title: 'Amount',
      dataIndex: 'amount',
      key: 'amount',
      width: 125,
      render: (value) => <Text strong>{currency(value)}</Text>
    },
    {
      title: 'Status',
      dataIndex: 'status',
      key: 'status',
      width: 95,
      render: (status) => <StatusTag status={status} />
    },
    {
      title: 'Created',
      dataIndex: 'createdAt',
      key: 'createdAt',
      width: 130,
      render: (value) => <span className="muted">{formatShortDate(value)}</span>
    },
    {
      title: '',
      key: 'action',
      width: 70,
      align: 'right',
      render: (_, order) => (
        <Button
          type="text"
          size="small"
          className="view-button"
          onClick={(event) => {
            event.stopPropagation();
            onView(order);
          }}
        >
          View <RightOutlined />
        </Button>
      )
    }
  ];

  return (
    <motion.div
      className="table-motion"
      initial={{ opacity: 0, y: 22 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.3, ease: easeOut }}
    >
      <Card className="soft-card panel-card" styles={{ body: { padding: '20px 18px 10px' } }}>
        <div className="panel-head">
          <Space direction="vertical" size={2}>
            <Text strong className="panel-title">Recent orders</Text>
            <Text className="panel-subtitle">A live view of orders processed by the gateway.</Text>
          </Space>
          <Segmented
            options={filterOptions}
            value={statusFilter}
            onChange={onStatusChange}
            className="order-filter"
          />
        </div>
        <div className="table-toolbar">
          <Input
            className="search-box"
            allowClear
            prefix={<SearchOutlined />}
            placeholder="Search customer or item"
            value={searchText}
            onChange={(event) => {
              const value = event.target.value;
              setSearchText(value);
              if (!value) onSearch('');
            }}
            onPressEnter={() => onSearch(searchText)}
          />
          <Button onClick={() => onSearch(searchText)}>Search</Button>
        </div>
        <Table
          rowKey="id"
          columns={columns}
          dataSource={orders}
          loading={loading}
          pagination={{ pageSize: 6, hideOnSinglePage: true, showSizeChanger: false }}
          scroll={{ x: 720 }}
          locale={{
            emptyText: (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="No orders match this view"
              />
            )
          }}
          onRow={(order, index) => ({
            className: 'order-row',
            onClick: () => onView(order),
            style: { cursor: 'pointer', animationDelay: `${Math.min(index, 5) * 45}ms` }
          })}
        />
      </Card>
    </motion.div>
  );
}
