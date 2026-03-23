# NiData Migration Guide - Git Folders & Documentation Reorganization

This guide explains the recent changes to NiData's repository structure and Databricks deployment.

## 🎯 What Changed?

### 1. **Databricks Git Folders Support**

Databricks has transitioned from "Repos" to "Git folders" with new path formats:

**Old Format:**
```
/Repos/<username>/NiData/
```

**New Format:**
```
/Workspace/Repos/<username>/NiData/
/Workspace/Users/<user-email>/NiData/
```

### 2. **Documentation Reorganization**

All documentation has been reorganized into a centralized `docs/` directory:

```
docs/
├── user-guides/
│   ├── deployment/          # All deployment guides
│   ├── operations/          # Operations and troubleshooting
│   └── testing/             # Testing guides
├── developer-guides/        # Development documentation
└── archive/                 # Historical documentation
```

### 3. **New Path Helper Utility**

A new utility module handles path detection automatically:
- Location: `databricks/utils/path_helper.py`
- Automatically detects repo location
- Handles Workspace vs DBFS paths
- Works with both old and new formats

---

## 🚀 What You Need to Do

### For Existing Databricks Users

#### Option 1: No Action Required (Recommended)

The notebooks **automatically detect** and handle the new path format. You don't need to do anything!

#### Option 2: Update to Latest Notebooks (Optional)

If you want the latest features:

1. **Pull latest changes:**
   ```bash
   # In Databricks Repos
   Repos → NiData → Pull from main branch
   ```

2. **Re-run Getting Started:**
   - Open: `databricks/notebooks/00_Getting_Started.py`
   - Run all cells
   - Verify path detection works

3. **Continue as normal:**
   - All notebooks now use the path helper
   - No manual configuration needed

### For New Users

Just follow the quick start guide! Everything is configured automatically.

**👉 [Databricks Quick Start Guide](docs/user-guides/deployment/databricks-quickstart.md)**

---

## 📚 Documentation Changes

### Old Locations → New Locations

| Old Location | New Location |
|---|---|
| `README.md` | `README.md` (updated) |
| `DEPLOYMENT_GUIDE.md` | `docs/user-guides/deployment/DEPLOYMENT_GUIDE.md` |
| `databricks/README.md` | `docs/user-guides/deployment/databricks-deployment.md` |
| `databricks/QUICKSTART.md` | `docs/user-guides/deployment/databricks-quickstart.md` |
| `docker/README.md` | `docs/user-guides/deployment/docker-deployment.md` |
| `TROUBLESHOOTING.md` | `docs/user-guides/operations/TROUBLESHOOTING.md` |
| `MANAGING_REFERENCE_DATA.md` | `docs/user-guides/operations/MANAGING_REFERENCE_DATA.md` |
| `UI_STYLING_GUIDE.md` | `docs/developer-guides/UI_STYLING_GUIDE.md` |
| `shared/docs/TESTING_*.md` | `docs/user-guides/testing/*.md` |

### New Documentation Index

All documentation is now indexed at:

**👉 [docs/README.md](docs/README.md)**

---

## 🔧 Technical Details

### Path Helper Usage

The path helper automatically handles three types of paths:

```python
from path_helper import create_path_helper

# Create helper
path_helper = create_path_helper(dbutils)

# Get different path types
workspace_path = path_helper.get_workspace_path('docker/app')
# → /Workspace/Repos/<user>/NiData/docker/app

dbfs_path = path_helper.get_dbfs_path('docker/app')
# → /Repos/<user>/NiData/docker/app

physical_path = path_helper.get_physical_path('docker/config/config.dev.yaml')
# → /dbfs/Workspace/Repos/<user>/NiData/docker/config/config.dev.yaml
```

### Updated Notebooks

The following notebooks have been updated:

1. **00_Getting_Started.py** - Now uses path helper
2. **01_Deploy_Schema.py** - Simplified with path helper
3. **02_Load_CSV_Data.py** - (Will be updated)
4. **03_Test_Application.py** - (Will be updated)

---

## ❓ Troubleshooting

### Issue: "Cannot find path_helper module"

**Solution:** The path helper is in `databricks/utils/`. Make sure you:
1. Pulled the latest changes from Git
2. The utils directory exists in your repo
3. The notebook is running from the correct location

### Issue: "Path detection not working"

**Solution:** Run the diagnostic command:
```python
path_helper.print_path_info()
```

This will show all detected paths and help identify issues.

### Issue: "Old notebooks not working"

**Solution:**
1. Pull latest changes: `Repos → NiData → Pull`
2. Re-run `00_Getting_Started.py`
3. If issues persist, contact support

### Issue: "Documentation links broken"

**Solution:** Documentation has moved to `docs/`. Update bookmarks:
- Main index: `docs/README.md`
- Deployment: `docs/user-guides/deployment/`
- Troubleshooting: `docs/user-guides/operations/`

---

## 📖 Additional Resources

- **[Databricks Git Folders Documentation](https://docs.databricks.com/aws/en/repos/)**
- **[What Happened to Databricks Repos?](https://docs.databricks.com/aws/en/repos/what-happened-repos)**
- **[NiData Documentation Index](docs/README.md)**

---

## 🤝 Need Help?

1. Check the [Troubleshooting Guide](docs/user-guides/operations/TROUBLESHOOTING.md)
2. Review the [Databricks Deployment Guide](docs/user-guides/deployment/databricks-deployment.md)
3. Open an issue on GitHub

---

**Last Updated:** January 2026
**Version:** 2.0.0
