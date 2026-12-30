import { Form, Input, InputNumber, Modal, Select, Typography } from 'antd';
import { CreditCardOutlined, ShoppingOutlined, UserOutlined } from '@ant-design/icons';

const { Text } = Typography;

export default function NewOrderModal({ open, loading, onCancel, onSubmit }) {
  const [form] = Form.useForm();

  const handleOk = async () => {
    try {
      const values = await form.validateFields();
      const created = await onSubmit(values);
      if (created) form.resetFields();
    } catch (error) {
      if (error?.errorFields) return;
    }
  };

  const handleCancel = () => {
    form.resetFields();
    onCancel();
  };

  return (
    <Modal
      open={open}
      onOk={handleOk}
      onCancel={handleCancel}
      okText="Create & charge"
      confirmLoading={loading}
      width={560}
      centered
      title={(
        <div>
          <div className="modal-title">Create a new order</div>
          <Text type="secondary" className="modal-subtitle">
            The order goes through orders-api and the payments sandbox.
          </Text>
        </div>
      )}
    >
      <Form
        form={form}
        layout="vertical"
        requiredMark={false}
        initialValues={{ paymentToken: 'tok_demo_visa' }}
        className="order-form"
      >
        <Form.Item
          name="customer"
          label="Customer"
          rules={[{ required: true, message: 'Enter the customer name' }]}
        >
          <Input prefix={<UserOutlined />} placeholder="e.g. Amina Bensalem" />
        </Form.Item>
        <Form.Item
          name="item"
          label="Item"
          rules={[{ required: true, message: 'Enter the item or service' }]}
        >
          <Input prefix={<ShoppingOutlined />} placeholder="e.g. Studio headphones" />
        </Form.Item>
        <div className="form-grid">
          <Form.Item
            name="amount"
            label="Amount (TND)"
            rules={[{ required: true, message: 'Enter an amount' }]}
          >
            <InputNumber
              min={1}
              step={1}
              precision={3}
              addonAfter="TND"
              style={{ width: '100%' }}
              placeholder="120.000"
            />
          </Form.Item>
          <Form.Item name="paymentToken" label="Payment method">
            <Select
              suffixIcon={<CreditCardOutlined />}
              options={[
                { value: 'tok_demo_visa', label: 'Visa •••• 4242' },
                { value: 'tok_demo_mc', label: 'Mastercard •••• 4444' }
              ]}
            />
          </Form.Item>
        </div>
      </Form>
    </Modal>
  );
}
