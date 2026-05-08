// 初始化UI元素
document.addEventListener('DOMContentLoaded', function() {
    console.log('页面加载完成，开始初始化...');
    // 设置范围滑块的值显示
    const topK = document.getElementById('topK');
    const topKValue = document.getElementById('topKValue');
    const minScore = document.getElementById('minScore');
    const minScoreValue = document.getElementById('minScoreValue');
    
    console.log('UI元素获取状态:', {
        topK: !!topK,
        topKValue: !!topKValue,
        minScore: !!minScore,
        minScoreValue: !!minScoreValue
    });

    topK.addEventListener('input', () => {
        topKValue.textContent = topK.value;
    });

    minScore.addEventListener('input', () => {
        minScoreValue.textContent = minScore.value;
    });
});

// 显示加载状态
function showLoading() {
    const container = document.getElementById('resultsContainer');
    container.innerHTML = `
        <div class="loading-container">
            <div class="loading-spinner"></div>
            <div class="loading-text">正在检索中，请稍候...</div>
        </div>
    `;
}

// 隐藏加载状态
function hideLoading() {
    // 加载状态会在显示结果时自动被覆盖
}

// 检查文本是否为JSON格式
function isJSONFormat(text) {
    try {
        // 尝试解析JSON
        const obj = JSON.parse(text);
        return typeof obj === 'object' && obj !== null;
    } catch (e) {
        // 如果不是标准JSON，尝试处理类似Python字典的格式
        try {
            // 将单引号转换为双引号，处理Python字典格式
            const jsonStr = text.replace(/'/g, '"').replace(/(\w+):/g, '"$1":');
            JSON.parse(jsonStr);
            return true;
        } catch (e2) {
            return false;
        }
    }
}

// 检查文本是否为键值对格式
function isKeyValueFormat(text) {
    try {
        // 尝试将文本按行分割，检查每行是否包含键值对分隔符
        const lines = text.trim().split('\n');
        const separators = [':', '：', '=', '＝'];
        return lines.every(line => {
            const trimmedLine = line.trim();
            return trimmedLine === '' || separators.some(sep => trimmedLine.includes(sep));
        });
    } catch (e) {
        return false;
    }
}

// 将键值对文本转换为表格 HTML
function convertKeyValueToTable(text) {
    const lines = String(text).split('\n').map(l => l.trim()).filter(l => l !== '');
    if (lines.length === 0) {
        return '<div class="original-content">无原文内容</div>';
    }

    let tableHtml = `
    <div style="overflow-x: auto; margin: 10px 0;">
        <table class="key-value-table">
            <thead>
                <tr style="background: #1f77b4; color: white;">
                    <th style="padding: 12px; text-align: left; border: 1px solid #ddd; font-weight: bold;">项目</th>
                    <th style="padding: 12px; text-align: left; border: 1px solid #ddd; font-weight: bold;">内容</th>
                </tr>
            </thead>
            <tbody>
    `;

    const separators = [':', '：', '=', '＝'];
    let rowIndex = 0;
    
    lines.forEach(line => {
        if (!line) return;
        
        // 处理表格格式的行（包含 | 分隔符）
        if (line.includes('|')) {
            const parts = line.split('|').map(part => part.trim()).filter(part => part !== '');
            if (parts.length >= 2) {
                const key = parts[0];
                let value = parts.slice(1).join(' | ');
                
                // 检查值是否是字典格式，如果是则进一步处理
                if (value.includes(':') && value.includes(',')) {
                    value = processDictValue(value);
                }
                
                const rowStyle = (rowIndex % 2 === 0) ? 'background: #f8f9fa;' : 'background: white;';
                const safeValue = value.replace(/\n/g, '<br>');
                tableHtml += `
                    <tr style="${rowStyle}">
                        <td style="padding: 10px; border: 1px solid #e0e0e0; font-weight: 500; color: #2c3e50;">${key}</td>
                        <td style="padding: 10px; border: 1px solid #e0e0e0; color: #34495e;">${safeValue}</td>
                    </tr>
                `;
                rowIndex += 1;
            }
        } else {
            // 原有的键值对处理逻辑
            let key = null, value = null;
            for (let sep of separators) {
                if (line.includes(sep)) {
                    const parts = line.split(sep);
                    if (parts.length >= 2) {
                        key = parts[0].trim();
                        value = parts.slice(1).join(sep).trim();
                        
                        // 检查值是否是字典格式
                        if (value.includes(':') && value.includes(',')) {
                            value = processDictValue(value);
                        }
                    }
                    break;
                }
            }

            if (key !== null && value !== null) {
                const rowStyle = (rowIndex % 2 === 0) ? 'background: #f8f9fa;' : 'background: white;';
                const safeValue = value.replace(/\n/g, '<br>');
                tableHtml += `
                    <tr style="${rowStyle}">
                        <td style="padding: 10px; border: 1px solid #e0e0e0; font-weight: 500; color: #2c3e50;">${key}</td>
                        <td style="padding: 10px; border: 1px solid #e0e0e0; color: #34495e;">${safeValue}</td>
                    </tr>
                `;
                rowIndex += 1;
            }
        }
    });

    tableHtml += `
            </tbody>
        </table>
    </div>
    `;

    return tableHtml;
}

// 处理字典格式的值
function processDictValue(dictStr) {
    try {
        // 清理字符串
        let cleanStr = dictStr
            .replace(/'/g, '"')
            .replace(/nan/g, 'null')
            .replace(/(\w+):/g, '"$1":')
            .replace(/(["']?)([\u4e00-\u9fa5a-zA-Z0-9_]+)(["']?)\s*:/g, '"$2":')
            .trim();
        
        // 确保是有效的JSON对象
        if (!cleanStr.startsWith('{')) cleanStr = '{' + cleanStr;
        if (!cleanStr.endsWith('}')) cleanStr = cleanStr + '}';
        
        const obj = JSON.parse(cleanStr);
        
        // 将对象转换为更易读的格式
        let result = '<div style="border: 1px solid #ddd; padding: 8px; background: #f9f9f9; border-radius: 4px;">';
        Object.keys(obj).forEach(key => {
            let value = obj[key];
            if (value === null || value === 'null') value = '无';
            result += `<div><strong>${key}:</strong> ${value}</div>`;
        });
        result += '</div>';
        
        return result;
    } catch (e) {
        console.error('处理字典值失败:', e);
        // 如果解析失败，返回原始值
        return dictStr;
    }
}

// 改进的JSON格式检查
function isJSONFormat(text) {
    // 如果是表格格式，先按表格处理
    if (text.includes('|') && text.split('\n').some(line => line.trim().includes('|'))) {
        return false;
    }
    
    try {
        const obj = JSON.parse(text);
        return typeof obj === 'object' && obj !== null;
    } catch (e) {
        // 如果不是标准JSON，尝试处理类似Python字典的格式
        try {
            let jsonStr = text
                .replace(/'/g, '"')
                .replace(/nan/g, 'null')
                .replace(/(["']?)([\u4e00-\u9fa5a-zA-Z0-9_]+)(["']?)\s*:/g, '"$2":')
                .trim();
            
            // 确保是完整的JSON对象
            if (!jsonStr.startsWith('{')) jsonStr = '{' + jsonStr;
            if (!jsonStr.endsWith('}')) jsonStr = jsonStr + '}';
            
            JSON.parse(jsonStr);
            return true;
        } catch (e2) {
            return false;
        }
    }
}

// 改进的键值对格式检查
function isKeyValueFormat(text) {
    try {
        const lines = text.trim().split('\n');
        const separators = [':', '：', '=', '＝', '|'];
        
        // 检查是否包含表格分隔符
        const hasTableFormat = lines.some(line => line.includes('|'));
        
        return lines.every(line => {
            const trimmedLine = line.trim();
            if (trimmedLine === '') return true;
            
            // 如果是表格格式，检查是否有足够的部分
            if (hasTableFormat && trimmedLine.includes('|')) {
                const parts = trimmedLine.split('|').filter(part => part.trim() !== '');
                return parts.length >= 2;
            }
            
            // 普通键值对格式
            return separators.some(sep => trimmedLine.includes(sep));
        });
    } catch (e) {
        return false;
    }
}

// 处理JSON格式数据
function convertJSONToTable(text) {
    let obj;
    try {
        // 如果传入的是字符串形式的字典，需要先处理一下
        if (typeof text === 'string') {
            // 检查是否是以{开头}结尾的字典格式
            if (text.trim().startsWith('{') && text.trim().endsWith('}')) {
                try {
                    // 预处理字符串，使其成为有效的JSON
                    let jsonStr = text
                        .replace(/'/g, '"')  // 替换单引号为双引号
                        .replace(/NaN|nan/g, '""')  // 将nan替换为空字符串
                        .replace(/:\s*"?([\u4e00-\u9fa5a-zA-Z0-9_\-\/\(\)]+)"?\s*([,}])/g, ':"$1"$2')  // 处理没有引号的值
                        .replace(/(["']?)([\u4e00-\u9fa5a-zA-Z0-9_]+)(["']?)\s*:/g, '"$2":')  // 处理键名
                        .replace(/\s+/g, ' ')  // 清理多余空格
                        .trim();

                    console.log('处理后的JSON字符串:', jsonStr);  // 调试用
                    obj = JSON.parse(jsonStr);
                } catch (e1) {
                    console.error('JSON转换失败:', e1);
                    // 如果解析失败，尝试按键值对方式处理
                    return convertKeyValueToTable(text);
                }
            } else {
                // 如果不是字典格式，按键值对处理
                return convertKeyValueToTable(text);
            }
        } else if (typeof text === 'object') {
            // 如果已经是对象了，直接使用
            obj = text;
        } else {
            throw new Error('不支持的数据类型');
        }
    } catch (e) {
        console.error('数据处理错误:', e);
        return '<div class="error">数据格式错误: ' + e.message + '</div>';
    }

    // 创建表格
    let tableHtml = `
    <div style="overflow-x: auto; margin: 10px 0;">
        <table class="key-value-table" style="width: 100%; border-collapse: collapse;">
            <thead>
                <tr style="background: #1f77b4; color: white;">
                    <th style="padding: 12px; text-align: left; border: 1px solid #ddd; font-weight: bold;">项目</th>
                    <th style="padding: 12px; text-align: left; border: 1px solid #ddd; font-weight: bold;">内容</th>
                </tr>
            </thead>
            <tbody>
    `;

    let rowIndex = 0;
    Object.keys(obj).forEach(key => {
        let value = obj[key];
        
        // 处理特殊值
        if (value === null || value === undefined) {
            value = '';
        } else if (typeof value === 'object') {
            value = JSON.stringify(value);
        }
        
        // 转换为字符串并处理换行
        const valueStr = String(value).replace(/\n/g, '<br>');
        
        const rowStyle = (rowIndex % 2 === 0) ? 'background: #f8f9fa;' : 'background: white;';
        tableHtml += `
            <tr style="${rowStyle}">
                <td style="padding: 10px; border: 1px solid #e0e0e0; font-weight: 500; color: #2c3e50;">${key}</td>
                <td style="padding: 10px; border: 1px solid #e0e0e0; color: #34495e;">${valueStr}</td>
            </tr>
        `;
        rowIndex += 1;
    });

    tableHtml += `
            </tbody>
        </table>
    </div>
    `;

    return tableHtml;
}


function convertToTable(text) {
    // 首先检查是否为JSON格式
    if (isJSONFormat(text)) {
        return convertJSONToTable(text);
    }
    // 否则使用键值对转换
    return convertKeyValueToTable(text);
}

// 处理图片URL列表
function processImageUrls(imageUrlsStr) {
    if (!imageUrlsStr || imageUrlsStr === '无' || imageUrlsStr === 'nan') {
        return [];
    }

    // 将字符串转换为数组
    const urlList = String(imageUrlsStr).split(',')
        .map(url => url.trim())
        .filter(url => {
            return url && 
                   url !== '无' && 
                   url !== 'nan' && 
                   url !== 'None' &&
                   (url.startsWith('http://') || url.startsWith('https://'));
        });

    return urlList;
}

// 渲染图片预览
function renderImagePreviews(urls) {
    if (!urls || !Array.isArray(urls) || urls.length === 0) {
        return '';
    }

    let html = '';

    // 图片链接行
    html += `
        <div style="margin: 10px 0; padding: 8px 12px; background: #f8f9fa; border-radius: 6px; border-left: 4px solid #1f77b4;">
            🖼️ 相关图片 (${urls.length}张): ${urls.map((url, index) => 
                `<a href="${url}" target="_blank" style="display: inline-block; padding: 4px 8px; margin: 0 4px; background: #1f77b4; color: white; text-decoration: none; border-radius: 4px; font-size: 12px;">图片${index + 1}</a>`
            ).join('')}
        </div>
    `;

    // 图片预览区域 - 所有图片并排显示在一行
    html += `
        <div style="display: flex; flex-wrap: nowrap; overflow-x: auto; gap: 8px; align-items: center; padding: 8px 0; margin: 8px 0;">
            ${urls.map((url, index) => `
                <div style="flex: 0 0 auto;">
                    <a href="${url}" target="_blank" style="display: block; text-decoration: none; position: relative;">
                        <img src="${url}" alt="预览图 ${index + 1}" 
                             style="width: 150px; height: 150px; object-fit: contain; border: 1px solid #ddd; border-radius: 4px; padding: 2px; background: white;"
                             onerror="this.onerror=null; this.src='static/img/image-error.png';">
                        <div style="position: absolute; bottom: 0; left: 0; right: 0; background: rgba(0,0,0,0.7); color: white; padding: 2px 4px; font-size: 10px; text-align: center; opacity: 0; transition: opacity 0.3s;">点击查看原图</div>
                    </a>
                </div>
            `).join('')}
        </div>
    `;

    // 添加悬停效果的JavaScript
    html += `
        <script>
            document.addEventListener('DOMContentLoaded', function() {
                const imageLinks = document.querySelectorAll('.image-preview-container a');
                imageLinks.forEach(link => {
                    link.addEventListener('mouseenter', function() {
                        const overlay = this.querySelector('div');
                        if (overlay) overlay.style.opacity = '1';
                    });
                    link.addEventListener('mouseleave', function() {
                        const overlay = this.querySelector('div');
                        if (overlay) overlay.style.opacity = '0';
                    });
                });
            });
        </script>
    `;

    return html;
}

// 显示搜索结果
// function displayResults(results) {
//     const container = document.getElementById('resultsContainer');
//     // container.innerHTML = ''; // 清空现有结果（包括加载状态）

//     if (!results || results.length === 0) {
//         container.innerHTML = '<div class="no-results">未找到相关结果</div>';
//         return;
//     }

//     // 获取最小分数阈值
//     const minScoreThreshold = parseFloat(document.getElementById('minScore').value);

//     // 获取语义优化开关状态
//     const useSemanticOptimization = document.getElementById('semanticSwitch').checked;
    
//     // 过滤结果 - 只显示达到最小 reranker 分数的结果
//     const filteredResults = results.filter(result => {
//         const rerankScore = result._rerank?.score;
//         // 如果有 reranker 分数，则使用它进行过滤；如果没有，则显示所有结果
//         return rerankScore === undefined || rerankScore >= minScoreThreshold;
//     });

//     if (filteredResults.length === 0) {
//         container.innerHTML = `
//             <div class="no-results">
//                 未找到符合相似度要求的结果
//                 <br>
//                 <small>当前最小相似度: ${minScoreThreshold}，请尝试调整阈值</small>
//             </div>
//         `;
//         return;
//     }

//     // 在结果顶部显示当前搜索模式
//     const searchModeIndicator = document.createElement('div');
//     searchModeIndicator.className = 'search-mode-indicator';
//     searchModeIndicator.innerHTML = `
//         <div class="mode-info">
//             🔍 搜索模式: 
//             <span class="mode-tag ${useSemanticOptimization ? 'semantic-on' : 'semantic-off'}">
//                 ${useSemanticOptimization ? '语义优化模式' : '基础检索模式'}
//             </span>
//             ${useSemanticOptimization ? 
//                 '<span class="mode-description">(使用语义分析优化查询)</span>' : 
//                 '<span class="mode-description">(使用原始查询进行检索)</span>'
//             }
//         </div>
//     `;
//     container.appendChild(searchModeIndicator);

//     filteredResults.forEach((result, index) => {
//         const resultCard = document.createElement('div');
//         resultCard.className = 'result-card';
        
//         // 构建分数显示 - 主要显示 reranker 分数
//         let scoreInfo = '';
//         const rerankScore = result._rerank?.score;
        
//         if (rerankScore !== undefined) {
//             // 显示 reranker 分数，并根据分数值设置颜色
//             const scoreColor = rerankScore >= 0.8 ? '#28a745' : 
//                              rerankScore >= 0.6 ? '#ffc107' : 
//                              rerankScore >= 0.4 ? '#fd7e14' : '#dc3545';
            
//             scoreInfo += `
//                 <span class="score-badge" style="background-color: ${scoreColor}">
//                     Reranker 分数: ${rerankScore.toFixed(4)}
//                 </span>
//             `;
//         }

//         if (useSemanticOptimization && result._semantic_optimization) {
//             scoreInfo += `
//                 <span class="semantic-badge">
//                     🧠 语义优化
//                 </span>
//             `;
//         }

//         const answerContent = result.standard_answer || '无答案';
//         // 兼容处理 raw_content，后端返回时可能为非字符串（对象/数组等）
//         let sourceRaw = result.raw_content;
//         let sourceContent;
//         if (sourceRaw === null || sourceRaw === undefined) {
//             sourceContent = '无原文';
//         } else if (typeof sourceRaw === 'string') {
//             sourceContent = sourceRaw.trim() || '无原文';
//         } else {
//             // 非字符串时将其序列化，避免在前端对其执行字符串方法时报错
//             try {
//                 sourceContent = JSON.stringify(sourceRaw, null, 2);
//             } catch (e) {
//                 sourceContent = String(sourceRaw);
//             }
//         }

//         // 检查原文是否为键值对格式，如果是则转换为表格（此处传入字符串）
//         const isKeyValue = isKeyValueFormat(sourceContent);
//         if (isKeyValue) {
//             sourceContent = convertToTable(sourceContent);
//         }

//         resultCard.innerHTML = `
//             <div>${scoreInfo}</div>
//             <div class="question-text">📝 问题: ${result.question || ''}</div>
            
//             <div class="answer-section">
//                 <div class="section-title">
//                     <span>💡 答案</span>
//                 </div>
//                 <div class="content-wrapper">
//                     <button class="copy-btn" onclick="copyText(this.parentElement.querySelector('.answer-content').textContent)">
//                     </button>
//                     <div class="answer-content">${answerContent}</div>
//                 </div>
//             </div>

//             <div class="source-section">
//                 <div class="section-title">
//                     <span>📃 原文</span>
//                     <div class="metadata">
//                         🏷️ 分类: ${result.header || ''} | 📁 来源: ${result.file_source || ''}
//                     </div>
//                 </div>
//                 <div class="content-wrapper">
//                     <button class="copy-btn" onclick="copyText(this.parentElement.querySelector('.source-content').textContent)">
//                     </button>
//                     <div class="source-content">${isKeyValue ? sourceContent : `<div class="text-content">${sourceContent}</div>`}</div>
//                 </div>
//             </div>

//             ${renderImagePreviews(processImageUrls(result.image_url))}
//         `;

//         container.appendChild(resultCard);
//     });
// }