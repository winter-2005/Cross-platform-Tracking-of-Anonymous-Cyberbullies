import torch
print("PyTorch版本:", torch.__version__)  # 应显示包含"cu126"
print("CUDA是否可用:", torch.cuda.is_available())  # 应返回True
print("GPU设备名称:", torch.cuda.get_device_name(0))  # 应显示"RTX 4060"