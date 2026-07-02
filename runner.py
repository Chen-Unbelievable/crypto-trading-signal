import os
import time

while True:
    print(f"\n开始运行 - {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 运行主程序
    result = os.system("python main.py")
    
    if result != 0:
        print(f"⚠️ main.py运行异常，退出码: {result}")
    
    print(f"等待5分钟...")
    time.sleep(300)