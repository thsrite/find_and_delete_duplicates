import os
import hashlib
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

def calculate_md5(file_path, chunk_size=8192):
    """分块计算文件的MD5值（移除内部进度条以用于并发）"""
    hash_md5 = hashlib.md5()
    try:
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(chunk_size), b""):
                hash_md5.update(chunk)
    except (IOError, OSError):
        return file_path, None
    return file_path, hash_md5.hexdigest()

def find_and_delete_duplicates_optimized(directory):
    """
    通过预筛选和并行计算，在指定目录中高效查找并删除重复文件。
    - 带有清晰的进度条
    - 自动排除 Synology 的 '@eaDir' 文件夹
    """
    start_time = time.time()
    if not os.path.isdir(directory):
        print(f"错误：提供的路径 '{directory}' 不是一个有效的目录。")
        return

    # --- 1. 预筛选：按文件大小对文件进行分组 ---
    print("步骤1: 正在扫描文件并按大小分组...")
    size_map = defaultdict(list)
    all_files = []
    
    # 遍历目录，并显式排除 '@eaDir'
    for root, dirs, files in os.walk(directory):
        # 关键优化：从待遍历的目录列表中移除 '@eaDir'
        if '@eaDir' in dirs:
            dirs.remove('@eaDir')
            
        for filename in files:
            all_files.append(os.path.join(root, filename))

    # 使用 tqdm 包装文件列表迭代，显示扫描进度
    for file_path in tqdm(all_files, desc="扫描文件", unit="个"):
        if not os.path.islink(file_path):
            try:
                file_size = os.path.getsize(file_path)
                size_map[file_size].append(file_path)
            except OSError:
                print(f"\n无法访问文件: {file_path}")

    potential_duplicates = {size: paths for size, paths in size_map.items() if len(paths) > 1}
    if not potential_duplicates:
        print("\n扫描完成，未发现大小相同的文件，不存在重复项。")
        return
    
    print(f"\n步骤1完成。发现 {len(potential_duplicates)} 组大小相同的文件。")

    # --- 2. 并行计算：对潜在重复文件计算MD5 ---
    files_to_hash = [path for paths in potential_duplicates.values() for path in paths]
    
    print("步骤2: 正在并行计算潜在重复文件的MD5值...")
    md5_map = defaultdict(list)
    
    with ThreadPoolExecutor() as executor:
        future_to_path = {executor.submit(calculate_md5, path): path for path in files_to_hash}
        
        # 使用单个总进度条，按文件数量更新
        for future in tqdm(as_completed(future_to_path), total=len(files_to_hash), desc="计算MD5", unit="个"):
            file_path, md5_hash = future.result()
            if md5_hash:
                md5_map[md5_hash].append(file_path)

    # --- 3. 识别并删除实际的重复文件 ---
    print("\n步骤2完成。开始识别并准备删除...")
    files_to_delete = []
    for md5_hash, file_paths in md5_map.items():
        if len(file_paths) > 1:
            file_paths.sort(key=os.path.getmtime)
            files_to_delete.extend(file_paths[:-1])
            print(f"发现重复 (MD5: {md5_hash}):")
            for path in file_paths[:-1]:
                print(f"  - 计划删除 (旧): {path}")
            print(f"  - 保留 (新): {file_paths[-1]}")
            
    # --- 4. 执行删除操作 ---
    if not files_to_delete:
        print("\n所有大小相同的文件内容均不相同，未发现重复文件。")
        end_time = time.time()
        print(f"\n总耗时: {end_time - start_time:.2f} 秒。")
        return

    print("\n准备删除以下文件，请确认：")
    for f in files_to_delete:
        print(f"  - {f}")
    
    print("\n3秒后将请求确认...")
    try:
        time.sleep(3)
        confirm = input("输入 'yes' 确认删除: ")
    except KeyboardInterrupt:
        print("\n操作被用户中断。")
        confirm = 'no'

    if confirm.lower() == 'yes':
        for file_path in tqdm(files_to_delete, desc="正在删除", unit="个"):
            try:
                os.remove(file_path)
            except OSError as e:
                tqdm.write(f"删除失败: {file_path}, 原因: {e}")
        print("删除操作完成。")
    else:
        print("操作已取消，未删除任何文件。")
        
    end_time = time.time()
    print(f"\n总耗时: {end_time - start_time:.2f} 秒。")

if __name__ == "__main__":
    target_directory = r'/volume1/homes/admin/Photos/' 
    find_and_delete_duplicates_optimized(target_directory)