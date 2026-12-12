def transform(rows, cutoff):
    return [row for row in rows if row[0] <= cutoff]
